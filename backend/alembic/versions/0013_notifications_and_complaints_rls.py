"""Phase 6 & 7: add tenant complaint_updates insert RLS, notification event_key idempotency, and SECURITY DEFINER dispatch helper.

Revision ID: 0013_notif_complaints_rls
Revises: 0012_email_verification_tokens
Create Date: 2026-12-15 13:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0013_notif_complaints_rls"
down_revision: Union[str, Sequence[str], None] = "0012_email_verification_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("event_key", sa.String(length=160), nullable=True))
    op.create_index(
        "uq_notifications_user_event_key",
        "notifications",
        ["user_id", "event_key"],
        unique=True,
        postgresql_where=sa.text("event_key IS NOT NULL"),
    )

    op.execute(
        "CREATE POLICY p_complaint_updates_tenant_insert ON complaint_updates FOR INSERT "
        "WITH CHECK (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM complaints c WHERE c.id = complaint_updates.complaint_id AND app_user_owns_tenant(c.tenant_id)"
        "));"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_dispatch_notification(
            p_owner_id UUID,
            p_user_id UUID,
            p_notification_type VARCHAR,
            p_title VARCHAR,
            p_message TEXT,
            p_payload JSONB,
            p_event_key VARCHAR
        )
        RETURNS UUID
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
            v_id UUID;
            v_user_id UUID;
        BEGIN
            v_user_id := p_user_id;
            IF v_user_id IS NULL AND p_owner_id IS NOT NULL THEN
                SELECT user_id INTO v_user_id FROM owner_profiles WHERE id = p_owner_id;
            END IF;
            IF v_user_id IS NULL THEN
                RETURN NULL;
            END IF;

            IF p_event_key IS NOT NULL THEN
                SELECT id INTO v_id
                FROM notifications
                WHERE user_id = v_user_id AND event_key = p_event_key
                LIMIT 1;
                IF v_id IS NOT NULL THEN
                    RETURN v_id;
                END IF;
            END IF;

            INSERT INTO notifications (
                id, owner_id, user_id, notification_type, title, message, payload, event_key, is_read
            )
            VALUES (
                gen_random_uuid(),
                p_owner_id,
                v_user_id,
                p_notification_type,
                p_title,
                p_message,
                COALESCE(p_payload, '{}'::jsonb),
                p_event_key,
                false
            )
            ON CONFLICT (user_id, event_key) WHERE event_key IS NOT NULL DO NOTHING
            RETURNING id INTO v_id;

            IF v_id IS NULL AND p_event_key IS NOT NULL THEN
                SELECT id INTO v_id
                FROM notifications
                WHERE user_id = v_user_id AND event_key = p_event_key
                LIMIT 1;
            END IF;

            RETURN v_id;
        END;
        $$;
        """
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION fn_dispatch_notification(UUID, UUID, VARCHAR, VARCHAR, TEXT, JSONB, VARCHAR) TO pgconnect_app;"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS fn_dispatch_notification(UUID, UUID, VARCHAR, VARCHAR, TEXT, JSONB, VARCHAR);"
    )
    op.execute("DROP POLICY IF EXISTS p_complaint_updates_tenant_insert ON complaint_updates;")
    op.drop_index("uq_notifications_user_event_key", table_name="notifications")
    op.drop_column("notifications", "event_key")
