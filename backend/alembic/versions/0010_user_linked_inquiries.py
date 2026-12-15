"""Phase 3 user-linked booking enquiries: nullable user_id, WITHDRAWN status, guest claim tokens, and user RLS.

Revision ID: 0010_user_linked_inquiries
Revises: 0009_booking_inquiries
Create Date: 2026-12-15 12:45:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0010_user_linked_inquiries"
down_revision: Union[str, Sequence[str], None] = "0009_booking_inquiries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("booking_inquiries", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("booking_inquiries", sa.Column("claim_token_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "booking_inquiries",
        sa.Column("claim_token_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "booking_inquiries",
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_foreign_key(
        "fk_booking_inquiries_user_id",
        "booking_inquiries",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_booking_inquiries_user_created",
        "booking_inquiries",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_booking_inquiries_claim_token_hash",
        "booking_inquiries",
        ["claim_token_hash"],
        unique=False,
    )

    op.drop_constraint("ck_booking_inquiries_status", "booking_inquiries", type_="check")
    op.create_check_constraint(
        "ck_booking_inquiries_status",
        "booking_inquiries",
        "status IN ('NEW', 'CONTACTED', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'CONVERTED')",
    )

    # Helper so users viewing /inquiries/me can safely read property summary & image under FORCE RLS.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_user_has_inquiry_for_property(p_property_id UUID)
        RETURNS BOOLEAN
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT EXISTS (
                SELECT 1
                FROM booking_inquiries bi
                WHERE bi.property_id = p_property_id
                  AND bi.user_id IS NOT NULL
                  AND bi.user_id = app_current_user_id()
            );
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION fn_user_has_inquiry_for_property(UUID) TO pgconnect_app;")

    op.execute(
        "CREATE POLICY p_booking_inquiries_user_read ON booking_inquiries FOR SELECT "
        "USING (user_id IS NOT NULL AND user_id = app_current_user_id());"
    )
    op.execute(
        "CREATE POLICY p_booking_inquiries_user_update ON booking_inquiries FOR UPDATE "
        "USING (user_id IS NOT NULL AND user_id = app_current_user_id()) "
        "WITH CHECK (user_id = app_current_user_id());"
    )
    op.execute(
        "CREATE POLICY p_pg_properties_user_inquiry_read ON pg_properties FOR SELECT "
        "USING (app_current_user_id() IS NOT NULL AND fn_user_has_inquiry_for_property(id));"
    )
    for tbl in ("property_images", "property_listings"):
        op.execute(
            f"CREATE POLICY p_{tbl}_user_inquiry_read ON {tbl} FOR SELECT "
            "USING (app_current_user_id() IS NOT NULL AND fn_user_has_inquiry_for_property(property_id));"
        )

    # Upgrade public enquiry submission function to attach optional authenticated user_id or single-use claim token hash.
    op.execute(
        "DROP FUNCTION IF EXISTS fn_public_submit_booking_inquiry("
        "UUID, VARCHAR, VARCHAR, VARCHAR, DATE, VARCHAR, TEXT, VARCHAR"
        ");"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_public_submit_booking_inquiry(
            p_property_id UUID,
            p_visitor_name VARCHAR,
            p_visitor_phone VARCHAR,
            p_visitor_email VARCHAR,
            p_preferred_move_in_date DATE,
            p_preferred_room_type VARCHAR,
            p_message TEXT,
            p_source_ip VARCHAR DEFAULT NULL,
            p_user_id UUID DEFAULT NULL,
            p_claim_token_hash VARCHAR DEFAULT NULL,
            p_claim_expires_at TIMESTAMPTZ DEFAULT NULL
        ) RETURNS UUID
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            v_owner_id UUID;
            v_inquiry_id UUID;
        BEGIN
            IF NOT app_is_property_publicly_listed(p_property_id) THEN
                RAISE EXCEPTION 'Property is not publicly listed' USING ERRCODE = 'P0002';
            END IF;

            SELECT owner_id INTO v_owner_id FROM pg_properties WHERE id = p_property_id;

            INSERT INTO booking_inquiries (
                owner_id,
                property_id,
                user_id,
                visitor_name,
                visitor_phone,
                visitor_email,
                preferred_move_in_date,
                preferred_room_type,
                message,
                status,
                source_ip,
                claim_token_hash,
                claim_token_expires_at
            ) VALUES (
                v_owner_id,
                p_property_id,
                p_user_id,
                p_visitor_name,
                p_visitor_phone,
                p_visitor_email,
                p_preferred_move_in_date,
                p_preferred_room_type,
                p_message,
                'NEW',
                p_source_ip,
                p_claim_token_hash,
                p_claim_expires_at
            )
            RETURNING id INTO v_inquiry_id;

            RETURN v_inquiry_id;
        END;
        $$;
        """
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION fn_public_submit_booking_inquiry("
        "UUID, VARCHAR, VARCHAR, VARCHAR, DATE, VARCHAR, TEXT, VARCHAR, UUID, VARCHAR, TIMESTAMPTZ"
        ") TO pgconnect_app;"
    )

    # Atomic single-use guest inquiry claiming function under RLS.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_claim_booking_inquiry(
            p_user_id UUID,
            p_token_hash VARCHAR
        ) RETURNS UUID
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            v_row booking_inquiries%ROWTYPE;
        BEGIN
            SELECT * INTO v_row
            FROM booking_inquiries
            WHERE claim_token_hash = p_token_hash
            FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Invalid inquiry claim token' USING ERRCODE = 'P0002';
            END IF;

            IF v_row.user_id IS NOT NULL THEN
                RAISE EXCEPTION 'Enquiry has already been claimed' USING ERRCODE = '23505';
            END IF;

            IF v_row.claim_token_expires_at IS NULL OR v_row.claim_token_expires_at <= now() THEN
                RAISE EXCEPTION 'Inquiry claim token has expired' USING ERRCODE = 'P0003';
            END IF;

            UPDATE booking_inquiries
            SET user_id = p_user_id,
                claimed_at = now(),
                claim_token_hash = NULL,
                claim_token_expires_at = NULL,
                updated_at = now()
            WHERE id = v_row.id;

            RETURN v_row.id;
        END;
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION fn_claim_booking_inquiry(UUID, VARCHAR) TO pgconnect_app;")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS fn_claim_booking_inquiry(UUID, VARCHAR);")
    op.execute(
        "DROP FUNCTION IF EXISTS fn_public_submit_booking_inquiry("
        "UUID, VARCHAR, VARCHAR, VARCHAR, DATE, VARCHAR, TEXT, VARCHAR, UUID, VARCHAR, TIMESTAMPTZ"
        ");"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_public_submit_booking_inquiry(
            p_property_id UUID,
            p_visitor_name VARCHAR,
            p_visitor_phone VARCHAR,
            p_visitor_email VARCHAR,
            p_preferred_move_in_date DATE,
            p_preferred_room_type VARCHAR,
            p_message TEXT,
            p_source_ip VARCHAR DEFAULT NULL
        ) RETURNS UUID
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
        DECLARE
            v_owner_id UUID;
            v_inquiry_id UUID;
        BEGIN
            IF NOT app_is_property_publicly_listed(p_property_id) THEN
                RAISE EXCEPTION 'Property is not publicly listed' USING ERRCODE = 'P0002';
            END IF;

            SELECT owner_id INTO v_owner_id FROM pg_properties WHERE id = p_property_id;

            INSERT INTO booking_inquiries (
                owner_id,
                property_id,
                visitor_name,
                visitor_phone,
                visitor_email,
                preferred_move_in_date,
                preferred_room_type,
                message,
                status,
                source_ip
            ) VALUES (
                v_owner_id,
                p_property_id,
                p_visitor_name,
                p_visitor_phone,
                p_visitor_email,
                p_preferred_move_in_date,
                p_preferred_room_type,
                p_message,
                'NEW',
                p_source_ip
            )
            RETURNING id INTO v_inquiry_id;

            RETURN v_inquiry_id;
        END;
        $$;
        """
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION fn_public_submit_booking_inquiry("
        "UUID, VARCHAR, VARCHAR, VARCHAR, DATE, VARCHAR, TEXT, VARCHAR"
        ") TO pgconnect_app;"
    )

    for tbl in ("property_images", "property_listings"):
        op.execute(f"DROP POLICY IF EXISTS p_{tbl}_user_inquiry_read ON {tbl};")
    op.execute("DROP POLICY IF EXISTS p_pg_properties_user_inquiry_read ON pg_properties;")
    op.execute("DROP POLICY IF EXISTS p_booking_inquiries_user_update ON booking_inquiries;")
    op.execute("DROP POLICY IF EXISTS p_booking_inquiries_user_read ON booking_inquiries;")
    op.execute("DROP FUNCTION IF EXISTS fn_user_has_inquiry_for_property(UUID);")

    op.execute("UPDATE booking_inquiries SET status = 'REJECTED' WHERE status = 'WITHDRAWN';")
    op.drop_constraint("ck_booking_inquiries_status", "booking_inquiries", type_="check")
    op.create_check_constraint(
        "ck_booking_inquiries_status",
        "booking_inquiries",
        "status IN ('NEW', 'CONTACTED', 'APPROVED', 'REJECTED', 'CONVERTED')",
    )

    op.drop_index("ix_booking_inquiries_claim_token_hash", table_name="booking_inquiries")
    op.drop_index("ix_booking_inquiries_user_created", table_name="booking_inquiries")
    op.drop_constraint("fk_booking_inquiries_user_id", "booking_inquiries", type_="foreignkey")
    op.drop_column("booking_inquiries", "claimed_at")
    op.drop_column("booking_inquiries", "claim_token_expires_at")
    op.drop_column("booking_inquiries", "claim_token_hash")
    op.drop_column("booking_inquiries", "user_id")
