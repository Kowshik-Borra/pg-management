"""Phase 3 schema updates: user account status, tenant activation token support, and audit log writer.

Revision ID: 0003_phase3_auth_and_audit
Revises: 0002_rls_policies
Create Date: 2026-12-09 14:46:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_auth_and_audit"
down_revision: Union[str, Sequence[str], None] = "0002_rls_policies"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add explicit account status (PENDING, ACTIVE, SUSPENDED) to users.
    op.add_column(
        "users",
        sa.Column("status", sa.String(length=20), server_default=sa.text("'ACTIVE'"), nullable=False),
    )
    op.execute("UPDATE users SET status = CASE WHEN is_active THEN 'ACTIVE' ELSE 'SUSPENDED' END;")
    op.create_check_constraint(
        "ck_users_users_status",
        "users",
        "status IN ('PENDING', 'ACTIVE', 'SUSPENDED')",
    )
    op.create_index("ix_users_status", "users", ["status"], unique=False)

    # 2. Extend password_reset_tokens to support single-use TENANT_ACTIVATION tokens.
    op.alter_column("password_reset_tokens", "user_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.add_column(
        "password_reset_tokens",
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "password_reset_tokens",
        sa.Column("purpose", sa.String(length=30), server_default=sa.text("'PASSWORD_RESET'"), nullable=False),
    )
    op.create_foreign_key(
        "fk_password_reset_tokens_tenant_id_tenants",
        "password_reset_tokens",
        "tenants",
        ["tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        "purpose IN ('PASSWORD_RESET', 'TENANT_ACTIVATION')",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        "(purpose = 'PASSWORD_RESET' AND user_id IS NOT NULL) OR "
        "(purpose = 'TENANT_ACTIVATION' AND (user_id IS NOT NULL OR tenant_id IS NOT NULL))",
    )
    op.create_index("ix_password_reset_tokens_tenant_id", "password_reset_tokens", ["tenant_id"], unique=False)

    # 3. Safe SECURITY DEFINER append-only writer for auth/system audit logs before session RLS exists.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_write_audit_log(
            p_owner_id UUID,
            p_actor_user_id UUID,
            p_actor_role VARCHAR(20),
            p_action VARCHAR(80),
            p_entity_type VARCHAR(80),
            p_entity_id UUID,
            p_old_values JSONB DEFAULT NULL,
            p_new_values JSONB DEFAULT NULL,
            p_ip_address VARCHAR(45) DEFAULT NULL
        )
        RETURNS UUID
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_id UUID;
        BEGIN
            INSERT INTO audit_logs (
                owner_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                old_values,
                new_values,
                ip_address
            )
            VALUES (
                p_owner_id,
                p_actor_user_id,
                p_actor_role,
                p_action,
                p_entity_type,
                p_entity_id,
                p_old_values,
                p_new_values,
                p_ip_address
            )
            RETURNING id INTO v_id;

            RETURN v_id;
        END;
        $$;
        """
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION fn_write_audit_log("
        "UUID, UUID, VARCHAR, VARCHAR, VARCHAR, UUID, JSONB, JSONB, VARCHAR"
        ") TO pgconnect_app;"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS fn_write_audit_log("
        "UUID, UUID, VARCHAR, VARCHAR, VARCHAR, UUID, JSONB, JSONB, VARCHAR"
        ");"
    )

    op.drop_index("ix_password_reset_tokens_tenant_id", table_name="password_reset_tokens")
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "fk_password_reset_tokens_tenant_id_tenants",
        "password_reset_tokens",
        type_="foreignkey",
    )
    op.drop_column("password_reset_tokens", "purpose")
    op.drop_column("password_reset_tokens", "tenant_id")
    op.execute("DELETE FROM password_reset_tokens WHERE user_id IS NULL;")
    op.alter_column("password_reset_tokens", "user_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)

    op.drop_index("ix_users_status", table_name="users")
    op.drop_constraint("ck_users_users_status", "users", type_="check")
    op.drop_column("users", "status")
