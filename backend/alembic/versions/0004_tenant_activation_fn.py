"""Add SECURITY DEFINER helper to link a newly activated user to an existing tenant row under RLS.

Revision ID: 0004_tenant_activation_fn
Revises: 0003_phase3_auth_and_audit
Create Date: 2026-12-09 14:52:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_tenant_activation_fn"
down_revision: Union[str, Sequence[str], None] = "0003_phase3_auth_and_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_link_tenant_user(
            p_tenant_id UUID,
            p_user_id UUID,
            p_email VARCHAR(255)
        )
        RETURNS VOID
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        BEGIN
            UPDATE tenants
            SET user_id = p_user_id,
                email = COALESCE(NULLIF(email, ''), p_email)
            WHERE id = p_tenant_id
              AND user_id IS NULL;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Tenant % not found or already activated', p_tenant_id
                    USING ERRCODE = 'check_violation';
            END IF;
        END;
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION fn_link_tenant_user(UUID, UUID, VARCHAR) TO pgconnect_app;")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS fn_link_tenant_user(UUID, UUID, VARCHAR);")
