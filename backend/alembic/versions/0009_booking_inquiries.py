"""Phase 3 booking inquiries schema: booking_inquiries with owner isolation and insert-only PUBLIC RLS.

Revision ID: 0009_booking_inquiries
Revises: 0008_food_menus
Create Date: 2026-12-13 12:30:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0009_booking_inquiries"
down_revision: Union[str, Sequence[str], None] = "0008_food_menus"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "booking_inquiries",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("visitor_name", sa.String(length=150), nullable=False),
        sa.Column("visitor_phone", sa.String(length=20), nullable=False),
        sa.Column("visitor_email", sa.String(length=255), nullable=True),
        sa.Column("preferred_move_in_date", sa.Date(), nullable=False),
        sa.Column("preferred_room_type", sa.String(length=20), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'NEW'"), nullable=False),
        sa.Column("owner_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("converted_booking_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "preferred_room_type IS NULL OR preferred_room_type IN ('SINGLE', 'DOUBLE', 'TRIPLE', 'SHARED')",
            name="ck_booking_inquiries_room_type",
        ),
        sa.CheckConstraint(
            "status IN ('NEW', 'CONTACTED', 'APPROVED', 'REJECTED', 'CONVERTED')",
            name="ck_booking_inquiries_status",
        ),
        sa.ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_booking_inquiries_property",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name="fk_booking_inquiries_reviewed_by",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["converted_booking_id"],
            ["bookings.id"],
            name="fk_booking_inquiries_booking",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_booking_inquiries"),
    )
    op.create_index(
        "ix_booking_inquiries_owner_status",
        "booking_inquiries",
        ["owner_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_booking_inquiries_property_status",
        "booking_inquiries",
        ["property_id", "status"],
        unique=False,
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON booking_inquiries TO pgconnect_app;")
    op.execute("ALTER TABLE booking_inquiries ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE booking_inquiries FORCE ROW LEVEL SECURITY;")
    op.execute(
        "CREATE POLICY p_booking_inquiries_super_admin ON booking_inquiries FOR ALL "
        "USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());"
    )
    op.execute(
        "CREATE POLICY p_booking_inquiries_owner ON booking_inquiries FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    # Visitors have zero direct SELECT/UPDATE/DELETE on booking_inquiries;
    # public submissions go exclusively through fn_public_submit_booking_inquiry().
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


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS fn_public_submit_booking_inquiry("
        "UUID, VARCHAR, VARCHAR, VARCHAR, DATE, VARCHAR, TEXT, VARCHAR"
        ");"
    )
    op.drop_index("ix_booking_inquiries_property_status", table_name="booking_inquiries")
    op.drop_index("ix_booking_inquiries_owner_status", table_name="booking_inquiries")
    op.drop_table("booking_inquiries")
