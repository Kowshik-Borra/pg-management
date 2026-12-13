"""Phase 4 schema updates: property status/unique name/lat-lng check, tenant PII minimization, booking/allocation statuses.

Revision ID: 0005_phase4_prop_tenant_book
Revises: 0004_tenant_activation_fn
Create Date: 2026-12-09 15:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase4_prop_tenant_book"
down_revision: Union[str, Sequence[str], None] = "0004_tenant_activation_fn"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. pg_properties: status (DRAFT | ACTIVE | ARCHIVED), unique name per owner, lat/lng pair check
    op.add_column(
        "pg_properties",
        sa.Column("status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False),
    )
    op.create_check_constraint(
        "ck_pg_properties_pg_properties_status",
        "pg_properties",
        "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
    )
    op.create_check_constraint(
        "ck_pg_properties_pg_properties_lat_lng_pair",
        "pg_properties",
        "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
    )
    op.create_index("ix_pg_properties_owner_status", "pg_properties", ["owner_id", "status"], unique=False)
    op.create_index(
        "uq_pg_properties_owner_name_lower",
        "pg_properties",
        ["owner_id", sa.text("lower(name)")],
        unique=True,
    )

    # 2. tenants: replace full id_proof_number with last-4 metadata + optional document reference
    op.add_column("tenants", sa.Column("id_proof_last4", sa.String(length=4), nullable=True))
    op.add_column("tenants", sa.Column("id_proof_doc_ref", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_tenants_tenants_id_proof_last4",
        "tenants",
        "id_proof_last4 IS NULL OR id_proof_last4 ~ '^[A-Za-z0-9]{4}$'",
    )
    op.drop_column("tenants", "id_proof_number")
    op.create_index(
        "uq_tenants_owner_email_lower",
        "tenants",
        ["owner_id", sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    # 3. bookings & bed_allocations: support CONFIRMED and CLOSED, plus same-day checkout (>= start_date)
    op.drop_constraint("ck_bookings_bookings_status", "bookings", type_="check")
    op.create_check_constraint(
        "ck_bookings_bookings_status",
        "bookings",
        "status IN ('PENDING', 'APPROVED', 'CONFIRMED', 'REJECTED', 'CANCELLED', 'EXPIRED')",
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_validate_allocation_booking()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_booking_status VARCHAR(20);
        BEGIN
            IF NEW.booking_id IS NOT NULL THEN
                SELECT status INTO v_booking_status FROM bookings WHERE id = NEW.booking_id;
                IF v_booking_status NOT IN ('APPROVED', 'CONFIRMED') THEN
                    RAISE EXCEPTION 'Booking % must be CONFIRMED or APPROVED to create a bed allocation (current status: %)',
                        NEW.booking_id, COALESCE(v_booking_status, 'MISSING')
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )

    op.drop_constraint("ck_bed_allocations_bed_allocations_status", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_status",
        "bed_allocations",
        "status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CLOSED', 'CANCELLED')",
    )
    op.drop_constraint("ck_bed_allocations_bed_allocations_checkout_required", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_checkout_required",
        "bed_allocations",
        "status NOT IN ('CHECKED_OUT', 'CLOSED') OR (checked_out_at IS NOT NULL AND end_date IS NOT NULL)",
    )
    op.drop_constraint("ck_bed_allocations_bed_allocations_dates", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_dates",
        "bed_allocations",
        "end_date IS NULL OR end_date >= start_date",
    )

    # 4. Update RLS tenant property helper to recognize CONFIRMED bookings
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_tenant_has_property_access(p_property_id UUID)
        RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
            SELECT EXISTS (
                SELECT 1 FROM bed_allocations ba
                WHERE ba.property_id = p_property_id
                  AND ba.tenant_id = app_current_tenant_id()
                  AND ba.status IN ('RESERVED', 'ACTIVE')
            )
            OR EXISTS (
                SELECT 1 FROM bookings bk
                WHERE bk.property_id = p_property_id
                  AND bk.tenant_id = app_current_tenant_id()
                  AND bk.status IN ('PENDING', 'APPROVED', 'CONFIRMED')
            );
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_tenant_has_property_access(p_property_id UUID)
        RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
            SELECT EXISTS (
                SELECT 1 FROM bed_allocations ba
                WHERE ba.property_id = p_property_id
                  AND ba.tenant_id = app_current_tenant_id()
                  AND ba.status IN ('RESERVED', 'ACTIVE')
            )
            OR EXISTS (
                SELECT 1 FROM bookings bk
                WHERE bk.property_id = p_property_id
                  AND bk.tenant_id = app_current_tenant_id()
                  AND bk.status IN ('PENDING', 'APPROVED')
            );
        $$;
        """
    )

    op.drop_constraint("ck_bed_allocations_bed_allocations_dates", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_dates",
        "bed_allocations",
        "end_date IS NULL OR end_date > start_date",
    )
    op.drop_constraint("ck_bed_allocations_bed_allocations_checkout_required", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_checkout_required",
        "bed_allocations",
        "status <> 'CHECKED_OUT' OR (checked_out_at IS NOT NULL AND end_date IS NOT NULL)",
    )
    op.drop_constraint("ck_bed_allocations_bed_allocations_status", "bed_allocations", type_="check")
    op.create_check_constraint(
        "ck_bed_allocations_bed_allocations_status",
        "bed_allocations",
        "status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CANCELLED')",
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_validate_allocation_booking()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_booking_status VARCHAR(20);
        BEGIN
            IF NEW.booking_id IS NOT NULL THEN
                SELECT status INTO v_booking_status FROM bookings WHERE id = NEW.booking_id;
                IF v_booking_status IS DISTINCT FROM 'APPROVED' THEN
                    RAISE EXCEPTION 'Booking % must be APPROVED to create a bed allocation (current status: %)',
                        NEW.booking_id, COALESCE(v_booking_status, 'MISSING')
                        USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.drop_constraint("ck_bookings_bookings_status", "bookings", type_="check")
    op.create_check_constraint(
        "ck_bookings_bookings_status",
        "bookings",
        "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED')",
    )

    op.drop_index("uq_tenants_owner_email_lower", table_name="tenants")
    op.add_column("tenants", sa.Column("id_proof_number", sa.String(length=100), nullable=True))
    op.drop_constraint("ck_tenants_tenants_id_proof_last4", "tenants", type_="check")
    op.drop_column("tenants", "id_proof_doc_ref")
    op.drop_column("tenants", "id_proof_last4")

    op.drop_index("uq_pg_properties_owner_name_lower", table_name="pg_properties")
    op.drop_index("ix_pg_properties_owner_status", table_name="pg_properties")
    op.drop_constraint("ck_pg_properties_pg_properties_lat_lng_pair", "pg_properties", type_="check")
    op.drop_constraint("ck_pg_properties_pg_properties_status", "pg_properties", type_="check")
    op.drop_column("pg_properties", "status")
