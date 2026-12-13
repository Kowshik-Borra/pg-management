"""Initial PostgreSQL 25-table schema, constraints, functions, and triggers.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-09 14:15:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. PostgreSQL extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist;")

    # 2. Shared trigger & RLS context helper functions
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_set_updated_at()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_role()
        RETURNS TEXT LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.current_role', true), '');
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_user_id()
        RETURNS UUID LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_owner_id()
        RETURNS UUID LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.current_owner_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_current_tenant_id()
        RETURNS UUID LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('app.current_tenant_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_is_super_admin()
        RETURNS BOOLEAN LANGUAGE sql STABLE AS $$
            SELECT COALESCE(current_setting('app.current_role', true) = 'SUPER_ADMIN', false);
        $$;
        """
    )

    # 3. Authentication tables (1 - 4)
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('SUPER_ADMIN', 'PG_OWNER', 'TENANT')", name="ck_users_users_role"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
    op.create_index("ix_users_role", "users", ["role"], unique=False)
    op.execute("CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();")

    op.create_table(
        "owner_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("business_name", sa.String(length=200), nullable=False),
        sa.Column("gst_number", sa.String(length=30), nullable=True),
        sa.Column("pan_number", sa.String(length=20), nullable=True),
        sa.Column("address_line", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("pincode", sa.String(length=15), nullable=True),
        sa.Column("approval_status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "approval_status IN ('PENDING', 'APPROVED', 'REJECTED', 'SUSPENDED')",
            name="ck_owner_profiles_owner_profiles_approval_status",
        ),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_owner_profiles_approved_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_owner_profiles_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_owner_profiles"),
        sa.UniqueConstraint("user_id", name="uq_owner_profiles_user_id"),
    )
    op.create_index("ix_owner_profiles_approval_status", "owner_profiles", ["approval_status"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_owner_profiles_updated_at BEFORE UPDATE ON owner_profiles "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_token_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_refresh_tokens_refresh_tokens_expiry"),
        sa.ForeignKeyConstraint(["replaced_by_token_id"], ["refresh_tokens.id"], name="fk_refresh_tokens_replaced_by_token_id_refresh_tokens", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_refresh_tokens_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_refresh_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"], unique=False)
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], unique=False)

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_password_reset_tokens_password_reset_tokens_expiry"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_password_reset_tokens_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_password_reset_tokens"),
        sa.UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"], unique=False)

    # 4. Property hierarchy tables (5 - 10)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_require_approved_owner()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_status VARCHAR(20);
        BEGIN
            SELECT approval_status INTO v_status FROM owner_profiles WHERE id = NEW.owner_id;
            IF v_status IS DISTINCT FROM 'APPROVED' THEN
                RAISE EXCEPTION 'Owner % must be APPROVED before managing properties (current status: %)',
                    NEW.owner_id, COALESCE(v_status, 'MISSING')
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )

    op.create_table(
        "pg_properties",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=220), nullable=False),
        sa.Column("property_type", sa.String(length=20), server_default=sa.text("'CO_LIVING'"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("address_line1", sa.Text(), nullable=False),
        sa.Column("address_line2", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("pincode", sa.String(length=15), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("amenities", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("house_rules", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("property_type IN ('MENS', 'WOMENS', 'CO_LIVING')", name="ck_pg_properties_pg_properties_type"),
        sa.ForeignKeyConstraint(["owner_id"], ["owner_profiles.id"], name="fk_pg_properties_owner_id_owner_profiles", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_pg_properties"),
        sa.UniqueConstraint("id", "owner_id", name="uq_pg_properties_id_owner"),
        sa.UniqueConstraint("slug", name="uq_pg_properties_slug"),
    )
    op.create_index("ix_pg_properties_owner_id", "pg_properties", ["owner_id"], unique=False)
    op.create_index("ix_pg_properties_city", "pg_properties", ["city"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_pg_properties_require_approved_owner BEFORE INSERT OR UPDATE OF owner_id "
        "ON pg_properties FOR EACH ROW EXECUTE FUNCTION fn_require_approved_owner();"
    )
    op.execute(
        "CREATE TRIGGER trg_pg_properties_updated_at BEFORE UPDATE ON pg_properties "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "property_images",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=False),
        sa.Column("caption", sa.String(length=255), nullable=True),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("display_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("display_order >= 0", name="ck_property_images_property_images_display_order"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_property_images_property", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_property_images"),
    )
    op.create_index("ix_property_images_property_id", "property_images", ["property_id"], unique=False)
    op.create_index(
        "uq_property_images_primary_per_property",
        "property_images",
        ["property_id"],
        unique=True,
        postgresql_where=sa.text("is_primary = true"),
    )

    op.create_table(
        "buildings",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_buildings_property", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_buildings"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_buildings_id_owner_property"),
        sa.UniqueConstraint("property_id", "name", name="uq_buildings_property_name"),
    )
    op.create_index("ix_buildings_owner_property", "buildings", ["owner_id", "property_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_buildings_updated_at BEFORE UPDATE ON buildings "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "floors",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("building_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("floor_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["building_id", "owner_id", "property_id"], ["buildings.id", "buildings.owner_id", "buildings.property_id"], name="fk_floors_building", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_floors"),
        sa.UniqueConstraint("building_id", "floor_number", name="uq_floors_building_number"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_floors_id_owner_property"),
    )
    op.create_index("ix_floors_building_id", "floors", ["building_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_floors_updated_at BEFORE UPDATE ON floors "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "rooms",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("room_number", sa.String(length=50), nullable=False),
        sa.Column("room_type", sa.String(length=30), server_default=sa.text("'SHARED'"), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("monthly_rent", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("security_deposit", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("amenities", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("capacity > 0", name="ck_rooms_rooms_capacity_positive"),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_rooms_rooms_monthly_rent_non_negative"),
        sa.CheckConstraint("room_type IN ('SINGLE', 'DOUBLE', 'TRIPLE', 'FOUR_SHARING', 'SHARED', 'DORMITORY')", name="ck_rooms_rooms_type"),
        sa.CheckConstraint("security_deposit >= 0", name="ck_rooms_rooms_security_deposit_non_negative"),
        sa.ForeignKeyConstraint(["floor_id", "owner_id", "property_id"], ["floors.id", "floors.owner_id", "floors.property_id"], name="fk_rooms_floor", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_rooms"),
        sa.UniqueConstraint("floor_id", "room_number", name="uq_rooms_floor_room_number"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_rooms_id_owner_property"),
    )
    op.create_index("ix_rooms_owner_property", "rooms", ["owner_id", "property_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_rooms_updated_at BEFORE UPDATE ON rooms "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "beds",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bed_number", sa.String(length=50), nullable=False),
        sa.Column("monthly_rent", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'AVAILABLE'"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_beds_beds_monthly_rent_non_negative"),
        sa.CheckConstraint("status IN ('AVAILABLE', 'RESERVED', 'OCCUPIED', 'MAINTENANCE')", name="ck_beds_beds_status"),
        sa.ForeignKeyConstraint(["room_id", "owner_id", "property_id"], ["rooms.id", "rooms.owner_id", "rooms.property_id"], name="fk_beds_room", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_beds"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_beds_id_owner_property"),
        sa.UniqueConstraint("room_id", "bed_number", name="uq_beds_room_bed_number"),
    )
    op.create_index("ix_beds_owner_property_status", "beds", ["owner_id", "property_id", "status"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_beds_updated_at BEFORE UPDATE ON beds "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    # 5. Tenant, booking, and allocation tables (11 - 13)
    op.create_table(
        "tenants",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("emergency_contact_name", sa.String(length=150), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=20), nullable=True),
        sa.Column("id_proof_type", sa.String(length=50), nullable=True),
        sa.Column("id_proof_number", sa.String(length=100), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("occupation", sa.String(length=120), nullable=True),
        sa.Column("permanent_address", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'PROSPECT'"), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('PROSPECT', 'ACTIVE', 'FORMER', 'BLACKLISTED')", name="ck_tenants_tenants_status"),
        sa.ForeignKeyConstraint(["owner_id"], ["owner_profiles.id"], name="fk_tenants_owner_id_owner_profiles", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_tenants_user_id_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_tenants"),
        sa.UniqueConstraint("id", "owner_id", name="uq_tenants_id_owner"),
        sa.UniqueConstraint("owner_id", "phone", name="uq_tenants_owner_phone"),
        sa.UniqueConstraint("user_id", name="uq_tenants_user_id"),
    )
    op.create_index("ix_tenants_owner_status", "tenants", ["owner_id", "status"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_tenants_updated_at BEFORE UPDATE ON tenants "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("preferred_room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("preferred_bed_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("requested_start_date", sa.Date(), nullable=False),
        sa.Column("requested_end_date", sa.Date(), nullable=True),
        sa.Column("agreed_monthly_rent", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("agreed_deposit", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("agreed_deposit >= 0", name="ck_bookings_bookings_deposit"),
        sa.CheckConstraint("agreed_monthly_rent >= 0", name="ck_bookings_bookings_rent"),
        sa.CheckConstraint("requested_end_date IS NULL OR requested_end_date > requested_start_date", name="ck_bookings_bookings_dates"),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED')", name="ck_bookings_bookings_status"),
        sa.ForeignKeyConstraint(["preferred_bed_id", "owner_id", "property_id"], ["beds.id", "beds.owner_id", "beds.property_id"], name="fk_bookings_preferred_bed", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["preferred_room_id", "owner_id", "property_id"], ["rooms.id", "rooms.owner_id", "rooms.property_id"], name="fk_bookings_preferred_room", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_bookings_property", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_bookings_reviewed_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["tenants.id", "tenants.owner_id"], name="fk_bookings_tenant", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_bookings"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_bookings_id_owner_property"),
    )
    op.create_index("ix_bookings_owner_property_status", "bookings", ["owner_id", "property_id", "status"], unique=False)
    op.create_index("ix_bookings_tenant_id", "bookings", ["tenant_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_bookings_updated_at BEFORE UPDATE ON bookings "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "bed_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bed_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("monthly_rent", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'RESERVED'"), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_in_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_out_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("end_date IS NULL OR end_date > start_date", name="ck_bed_allocations_bed_allocations_dates"),
        sa.CheckConstraint("monthly_rent >= 0", name="ck_bed_allocations_bed_allocations_rent"),
        sa.CheckConstraint("status <> 'ACTIVE' OR (checked_in_at IS NOT NULL AND checked_in_by IS NOT NULL)", name="ck_bed_allocations_bed_allocations_checkin_required"),
        sa.CheckConstraint("status <> 'CHECKED_OUT' OR (checked_out_at IS NOT NULL AND end_date IS NOT NULL)", name="ck_bed_allocations_bed_allocations_checkout_required"),
        sa.CheckConstraint("status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CANCELLED')", name="ck_bed_allocations_bed_allocations_status"),
        sa.ForeignKeyConstraint(["bed_id", "owner_id", "property_id"], ["beds.id", "beds.owner_id", "beds.property_id"], name="fk_bed_allocations_bed", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["booking_id", "owner_id", "property_id"], ["bookings.id", "bookings.owner_id", "bookings.property_id"], name="fk_bed_allocations_booking", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["checked_in_by"], ["users.id"], name="fk_bed_allocations_checked_in_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["checked_out_by"], ["users.id"], name="fk_bed_allocations_checked_out_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_bed_allocations_property", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["tenants.id", "tenants.owner_id"], name="fk_bed_allocations_tenant", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_bed_allocations"),
        sa.UniqueConstraint("id", "owner_id", "property_id", "tenant_id", name="uq_bed_allocations_id_owner_property_tenant"),
        postgresql.ExcludeConstraint(
            ("bed_id", "="),
            (sa.text("daterange(start_date, end_date, '[)')"), "&&"),
            name="excl_bed_allocations_no_overlap",
            using="gist",
            where=sa.text("status IN ('RESERVED', 'ACTIVE')"),
        ),
    )
    op.create_index("ix_bed_allocations_owner_property_status", "bed_allocations", ["owner_id", "property_id", "status"], unique=False)
    op.create_index("ix_bed_allocations_tenant_id", "bed_allocations", ["tenant_id"], unique=False)
    op.create_index("ix_bed_allocations_bed_id", "bed_allocations", ["bed_id"], unique=False)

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
    op.execute(
        "CREATE TRIGGER trg_bed_allocations_validate_booking BEFORE INSERT ON bed_allocations "
        "FOR EACH ROW EXECUTE FUNCTION fn_validate_allocation_booking();"
    )
    op.execute(
        "CREATE TRIGGER trg_bed_allocations_updated_at BEFORE UPDATE ON bed_allocations "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    # 6. Financial management tables (14 - 20)
    op.create_table(
        "rent_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_number", sa.String(length=50), nullable=False),
        sa.Column("billing_period_start", sa.Date(), nullable=False),
        sa.Column("billing_period_end", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount_due", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("balance_due", sa.Numeric(precision=12, scale=2), sa.Computed("amount_due - amount_paid", persisted=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'ISSUED'"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_due > 0", name="ck_rent_invoices_rent_invoices_amount_due"),
        sa.CheckConstraint("amount_paid >= 0 AND amount_paid <= amount_due", name="ck_rent_invoices_rent_invoices_amount_paid"),
        sa.CheckConstraint("billing_period_end > billing_period_start", name="ck_rent_invoices_rent_invoices_period"),
        sa.CheckConstraint("status IN ('DRAFT', 'ISSUED', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', 'VOID')", name="ck_rent_invoices_rent_invoices_status"),
        sa.ForeignKeyConstraint(
            ["allocation_id", "owner_id", "property_id", "tenant_id"],
            ["bed_allocations.id", "bed_allocations.owner_id", "bed_allocations.property_id", "bed_allocations.tenant_id"],
            name="fk_rent_invoices_allocation",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rent_invoices"),
        sa.UniqueConstraint("id", "owner_id", "tenant_id", name="uq_rent_invoices_id_owner_tenant"),
        sa.UniqueConstraint("owner_id", "invoice_number", name="uq_rent_invoices_owner_number"),
    )
    op.create_index(
        "uq_rent_invoices_allocation_period",
        "rent_invoices",
        ["allocation_id", "billing_period_start", "billing_period_end"],
        unique=True,
        postgresql_where=sa.text("status <> 'VOID'"),
    )
    op.create_index("ix_rent_invoices_owner_tenant_status", "rent_invoices", ["owner_id", "tenant_id", "status"], unique=False)
    op.create_index("ix_rent_invoices_due_date", "rent_invoices", ["due_date"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_rent_invoices_updated_at BEFORE UPDATE ON rent_invoices "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "rent_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_reference", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("refunded_amount", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("payment_method", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'COMPLETED'"), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("allocated_amount >= 0 AND allocated_amount <= amount", name="ck_rent_payments_rent_payments_allocated"),
        sa.CheckConstraint("amount > 0", name="ck_rent_payments_rent_payments_amount"),
        sa.CheckConstraint("payment_method IN ('CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'CHEQUE')", name="ck_rent_payments_rent_payments_method"),
        sa.CheckConstraint("refunded_amount >= 0 AND refunded_amount <= amount", name="ck_rent_payments_rent_payments_refunded"),
        sa.CheckConstraint("status IN ('PENDING', 'COMPLETED', 'VOIDED', 'REFUNDED', 'PARTIALLY_REFUNDED')", name="ck_rent_payments_rent_payments_status"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_rent_payments_property", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name="fk_rent_payments_recorded_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["tenants.id", "tenants.owner_id"], name="fk_rent_payments_tenant", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["voided_by"], ["users.id"], name="fk_rent_payments_voided_by_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_rent_payments"),
        sa.UniqueConstraint("id", "owner_id", "tenant_id", name="uq_rent_payments_id_owner_tenant"),
        sa.UniqueConstraint("owner_id", "payment_reference", name="uq_rent_payments_owner_reference"),
    )
    op.create_index("ix_rent_payments_owner_tenant_status", "rent_payments", ["owner_id", "tenant_id", "status"], unique=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_prevent_completed_payment_delete()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED') THEN
                RAISE EXCEPTION 'Completed payment % cannot be physically deleted; void or refund instead', OLD.id
                    USING ERRCODE = 'check_violation';
            END IF;
            RETURN OLD;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_rent_payments_no_delete_completed BEFORE DELETE ON rent_payments "
        "FOR EACH ROW EXECUTE FUNCTION fn_prevent_completed_payment_delete();"
    )
    op.execute(
        "CREATE TRIGGER trg_rent_payments_updated_at BEFORE UPDATE ON rent_payments "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "payment_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'APPLIED'"), nullable=False),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payment_allocations_payment_allocations_amount"),
        sa.CheckConstraint("status IN ('APPLIED', 'REVERSED')", name="ck_payment_allocations_payment_allocations_status"),
        sa.ForeignKeyConstraint(["invoice_id", "owner_id", "tenant_id"], ["rent_invoices.id", "rent_invoices.owner_id", "rent_invoices.tenant_id"], name="fk_payment_allocations_invoice", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id", "owner_id", "tenant_id"], ["rent_payments.id", "rent_payments.owner_id", "rent_payments.tenant_id"], name="fk_payment_allocations_payment", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_payment_allocations"),
    )
    op.create_index(
        "uq_payment_allocations_active_pair",
        "payment_allocations",
        ["payment_id", "invoice_id"],
        unique=True,
        postgresql_where=sa.text("status = 'APPLIED'"),
    )
    op.create_index("ix_payment_allocations_invoice_id", "payment_allocations", ["invoice_id"], unique=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_sync_payment_allocation()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_payment rent_payments%ROWTYPE;
            v_invoice rent_invoices%ROWTYPE;
            v_new_paid NUMERIC(12, 2);
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'APPLIED' THEN
                    RETURN NEW;
                END IF;
                SELECT * INTO v_payment FROM rent_payments WHERE id = NEW.payment_id FOR UPDATE;
                SELECT * INTO v_invoice FROM rent_invoices WHERE id = NEW.invoice_id FOR UPDATE;
                IF v_payment.status <> 'COMPLETED' THEN
                    RAISE EXCEPTION 'Only COMPLETED payments can be allocated (payment % is %)',
                        NEW.payment_id, v_payment.status USING ERRCODE = 'check_violation';
                END IF;
                IF v_invoice.status = 'VOID' THEN
                    RAISE EXCEPTION 'Cannot allocate payment to VOID invoice %', NEW.invoice_id
                        USING ERRCODE = 'check_violation';
                END IF;
                IF (v_payment.allocated_amount + NEW.amount) > (v_payment.amount - v_payment.refunded_amount) THEN
                    RAISE EXCEPTION 'Allocation (%) exceeds remaining unallocated payment amount (%)',
                        NEW.amount, (v_payment.amount - v_payment.refunded_amount - v_payment.allocated_amount)
                        USING ERRCODE = 'check_violation';
                END IF;
                IF (v_invoice.amount_paid + NEW.amount) > v_invoice.amount_due THEN
                    RAISE EXCEPTION 'Allocation (%) exceeds remaining invoice balance (%)',
                        NEW.amount, (v_invoice.amount_due - v_invoice.amount_paid)
                        USING ERRCODE = 'check_violation';
                END IF;
                v_new_paid := v_invoice.amount_paid + NEW.amount;
                UPDATE rent_payments SET allocated_amount = allocated_amount + NEW.amount WHERE id = NEW.payment_id;
                UPDATE rent_invoices
                SET amount_paid = v_new_paid,
                    status = CASE
                        WHEN v_new_paid = amount_due THEN 'PAID'
                        WHEN v_new_paid > 0 THEN 'PARTIALLY_PAID'
                        ELSE 'ISSUED'
                    END
                WHERE id = NEW.invoice_id;
                RETURN NEW;
            ELSIF TG_OP = 'UPDATE' THEN
                IF OLD.status = 'APPLIED' AND NEW.status = 'REVERSED' THEN
                    SELECT * INTO v_payment FROM rent_payments WHERE id = OLD.payment_id FOR UPDATE;
                    SELECT * INTO v_invoice FROM rent_invoices WHERE id = OLD.invoice_id FOR UPDATE;
                    v_new_paid := GREATEST(0.00, v_invoice.amount_paid - OLD.amount);
                    UPDATE rent_payments SET allocated_amount = GREATEST(0.00, allocated_amount - OLD.amount) WHERE id = OLD.payment_id;
                    UPDATE rent_invoices
                    SET amount_paid = v_new_paid,
                        status = CASE
                            WHEN status = 'VOID' THEN 'VOID'
                            WHEN v_new_paid = 0 THEN 'ISSUED'
                            WHEN v_new_paid < amount_due THEN 'PARTIALLY_PAID'
                            ELSE 'PAID'
                        END
                    WHERE id = OLD.invoice_id;
                    IF NEW.reversed_at IS NULL THEN
                        NEW.reversed_at := now();
                    END IF;
                END IF;
                RETURN NEW;
            ELSIF TG_OP = 'DELETE' THEN
                IF OLD.status = 'APPLIED' THEN
                    RAISE EXCEPTION 'Cannot delete APPLIED payment allocation %; reverse it instead', OLD.id
                        USING ERRCODE = 'check_violation';
                END IF;
                RETURN OLD;
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_payment_allocations_sync BEFORE INSERT OR UPDATE OR DELETE ON payment_allocations "
        "FOR EACH ROW EXECUTE FUNCTION fn_sync_payment_allocation();"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_void_payment_reverse_allocations()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status <> 'VOIDED' AND NEW.status = 'VOIDED' THEN
                UPDATE payment_allocations
                SET status = 'REVERSED', reversed_at = now()
                WHERE payment_id = NEW.id AND status = 'APPLIED';
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_rent_payments_void_reverse_allocations AFTER UPDATE OF status ON rent_payments "
        "FOR EACH ROW EXECUTE FUNCTION fn_void_payment_reverse_allocations();"
    )

    op.create_table(
        "payment_refunds",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'COMPLETED'"), nullable=False),
        sa.Column("refunded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payment_refunds_payment_refunds_amount"),
        sa.CheckConstraint("status IN ('PENDING', 'COMPLETED', 'FAILED', 'CANCELLED')", name="ck_payment_refunds_payment_refunds_status"),
        sa.ForeignKeyConstraint(["payment_id", "owner_id", "tenant_id"], ["rent_payments.id", "rent_payments.owner_id", "rent_payments.tenant_id"], name="fk_payment_refunds_payment", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["refunded_by"], ["users.id"], name="fk_payment_refunds_refunded_by_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_payment_refunds"),
    )
    op.create_index("ix_payment_refunds_payment_id", "payment_refunds", ["payment_id"], unique=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_validate_payment_refund()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_payment rent_payments%ROWTYPE;
            v_refundable NUMERIC(12, 2);
        BEGIN
            IF NEW.status <> 'COMPLETED' THEN
                RETURN NEW;
            END IF;
            SELECT * INTO v_payment FROM rent_payments WHERE id = NEW.payment_id FOR UPDATE;
            IF v_payment.status NOT IN ('COMPLETED', 'PARTIALLY_REFUNDED') THEN
                RAISE EXCEPTION 'Cannot refund payment % in status %', NEW.payment_id, v_payment.status
                    USING ERRCODE = 'check_violation';
            END IF;
            v_refundable := v_payment.amount - v_payment.refunded_amount - v_payment.allocated_amount;
            IF NEW.amount > v_refundable THEN
                RAISE EXCEPTION 'Refund amount (%) exceeds refundable balance (%)', NEW.amount, v_refundable
                    USING ERRCODE = 'check_violation';
            END IF;
            UPDATE rent_payments
            SET refunded_amount = refunded_amount + NEW.amount,
                status = CASE WHEN (refunded_amount + NEW.amount) = amount THEN 'REFUNDED' ELSE 'PARTIALLY_REFUNDED' END
            WHERE id = NEW.payment_id;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_payment_refunds_validate BEFORE INSERT ON payment_refunds "
        "FOR EACH ROW EXECUTE FUNCTION fn_validate_payment_refund();"
    )

    op.create_table(
        "deposits",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("allocation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agreed_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("agreed_amount >= 0", name="ck_deposits_deposits_agreed_amount"),
        sa.CheckConstraint("status IN ('PENDING', 'HELD', 'PARTIALLY_REFUNDED', 'SETTLED', 'FORFEITED')", name="ck_deposits_deposits_status"),
        sa.ForeignKeyConstraint(
            ["allocation_id", "owner_id", "property_id", "tenant_id"],
            ["bed_allocations.id", "bed_allocations.owner_id", "bed_allocations.property_id", "bed_allocations.tenant_id"],
            name="fk_deposits_allocation",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_deposits"),
        sa.UniqueConstraint("allocation_id", name="uq_deposits_allocation_id"),
        sa.UniqueConstraint("id", "owner_id", "tenant_id", name="uq_deposits_id_owner_tenant"),
    )
    op.create_index("ix_deposits_owner_tenant", "deposits", ["owner_id", "tenant_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_deposits_updated_at BEFORE UPDATE ON deposits "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "deposit_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("deposit_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("txn_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reference_number", sa.String(length=100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount <> 0 AND (txn_type = 'ADJUSTMENT' OR amount > 0)", name="ck_deposit_transactions_deposit_transactions_amount"),
        sa.CheckConstraint("txn_type IN ('COLLECTION', 'DEDUCTION', 'REFUND', 'ADJUSTMENT')", name="ck_deposit_transactions_deposit_transactions_type"),
        sa.ForeignKeyConstraint(["deposit_id", "owner_id", "tenant_id"], ["deposits.id", "deposits.owner_id", "deposits.tenant_id"], name="fk_deposit_transactions_deposit", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name="fk_deposit_transactions_recorded_by_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_deposit_transactions"),
    )
    op.create_index("ix_deposit_transactions_deposit_id", "deposit_transactions", ["deposit_id", "occurred_at"], unique=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_get_deposit_balance(p_deposit_id UUID)
        RETURNS NUMERIC(12, 2) LANGUAGE sql STABLE AS $$
            SELECT COALESCE(SUM(
                CASE
                    WHEN txn_type IN ('COLLECTION', 'ADJUSTMENT') THEN amount
                    WHEN txn_type IN ('DEDUCTION', 'REFUND') THEN -amount
                    ELSE 0.00
                END
            ), 0.00)::NUMERIC(12, 2)
            FROM deposit_transactions
            WHERE deposit_id = p_deposit_id;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_validate_deposit_transaction()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_balance NUMERIC(12, 2);
            v_delta NUMERIC(12, 2);
            v_new_balance NUMERIC(12, 2);
        BEGIN
            IF TG_OP IN ('UPDATE', 'DELETE') THEN
                RAISE EXCEPTION 'Deposit transactions are immutable ledger entries; insert an ADJUSTMENT instead'
                    USING ERRCODE = 'check_violation';
            END IF;
            PERFORM 1 FROM deposits WHERE id = NEW.deposit_id FOR UPDATE;
            v_balance := fn_get_deposit_balance(NEW.deposit_id);
            v_delta := CASE WHEN NEW.txn_type IN ('COLLECTION', 'ADJUSTMENT') THEN NEW.amount ELSE -NEW.amount END;
            v_new_balance := v_balance + v_delta;
            IF v_new_balance < 0 THEN
                RAISE EXCEPTION 'Deposit transaction delta (%) exceeds available balance (%)', v_delta, v_balance
                    USING ERRCODE = 'check_violation';
            END IF;
            UPDATE deposits
            SET status = CASE
                WHEN v_new_balance > 0 THEN 'HELD'
                WHEN v_new_balance = 0 AND NEW.txn_type IN ('REFUND', 'DEDUCTION') THEN 'SETTLED'
                ELSE status
            END
            WHERE id = NEW.deposit_id;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_deposit_transactions_validate BEFORE INSERT OR UPDATE OR DELETE ON deposit_transactions "
        "FOR EACH ROW EXECUTE FUNCTION fn_validate_deposit_transaction();"
    )

    op.create_table(
        "expenses",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("vendor_name", sa.String(length=150), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("receipt_url", sa.Text(), nullable=True),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_expenses_expenses_amount"),
        sa.CheckConstraint("category IN ('ELECTRICITY', 'WATER', 'INTERNET', 'MAINTENANCE', 'STAFF_SALARY', 'HOUSEKEEPING', 'TAX', 'OTHER')", name="ck_expenses_expenses_category"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_expenses_property", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name="fk_expenses_recorded_by_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_expenses"),
    )
    op.create_index("ix_expenses_owner_property_date", "expenses", ["owner_id", "property_id", "expense_date"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_expenses_updated_at BEFORE UPDATE ON expenses "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    # 7. Operations & auditing tables (21 - 25)
    op.create_table(
        "complaints",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("priority", sa.String(length=20), server_default=sa.text("'MEDIUM'"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'OPEN'"), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("category IN ('PLUMBING', 'ELECTRICAL', 'CLEANING', 'FOOD', 'WIFI', 'SECURITY', 'NOISE', 'OTHER')", name="ck_complaints_complaints_category"),
        sa.CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')", name="ck_complaints_complaints_priority"),
        sa.CheckConstraint("status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')", name="ck_complaints_complaints_status"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_complaints_property", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["room_id", "owner_id", "property_id"], ["rooms.id", "rooms.owner_id", "rooms.property_id"], name="fk_complaints_room", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["tenants.id", "tenants.owner_id"], name="fk_complaints_tenant", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_complaints"),
        sa.UniqueConstraint("id", "owner_id", name="uq_complaints_id_owner"),
    )
    op.create_index("ix_complaints_owner_property_status", "complaints", ["owner_id", "property_id", "status"], unique=False)
    op.create_index("ix_complaints_tenant_id", "complaints", ["tenant_id"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_complaints_updated_at BEFORE UPDATE ON complaints "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "complaint_updates",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("complaint_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("old_status", sa.String(length=20), nullable=True),
        sa.Column("new_status", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("new_status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')", name="ck_complaint_updates_complaint_updates_new_status"),
        sa.ForeignKeyConstraint(["complaint_id", "owner_id"], ["complaints.id", "complaints.owner_id"], name="fk_complaint_updates_complaint", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_complaint_updates_updated_by_users", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_complaint_updates"),
    )
    op.create_index("ix_complaint_updates_complaint_id", "complaint_updates", ["complaint_id", "created_at"], unique=False)

    op.create_table(
        "announcements",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("expires_at IS NULL OR expires_at > published_at", name="ck_announcements_announcements_expiry"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_announcements_created_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["property_id", "owner_id"], ["pg_properties.id", "pg_properties.owner_id"], name="fk_announcements_property", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_announcements"),
    )
    op.create_index("ix_announcements_owner_property_pub", "announcements", ["owner_id", "property_id", "published_at"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_announcements_updated_at BEFORE UPDATE ON announcements "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();"
    )

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("notification_type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["owner_profiles.id"], name="fk_notifications_owner_id_owner_profiles", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_notifications_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index("ix_notifications_user_read", "notifications", ["user_id", "is_read", "created_at"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.String(length=20), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("old_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name="fk_audit_logs_actor_user_id_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_id"], ["owner_profiles.id"], name="fk_audit_logs_owner_id_owner_profiles", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_owner_created", "audit_logs", ["owner_id", "created_at"], unique=False)
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"], unique=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_audit_logs_append_only()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only; % operations are prohibited', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION fn_audit_logs_append_only();"
    )


def downgrade() -> None:
    # Drop tables in reverse dependency order (cascades drop table-level triggers & indexes).
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("announcements")
    op.drop_table("complaint_updates")
    op.drop_table("complaints")
    op.drop_table("expenses")
    op.drop_table("deposit_transactions")
    op.drop_table("deposits")
    op.drop_table("payment_refunds")
    op.drop_table("payment_allocations")
    op.drop_table("rent_payments")
    op.drop_table("rent_invoices")
    op.drop_table("bed_allocations")
    op.drop_table("bookings")
    op.drop_table("tenants")
    op.drop_table("beds")
    op.drop_table("rooms")
    op.drop_table("floors")
    op.drop_table("buildings")
    op.drop_table("property_images")
    op.drop_table("pg_properties")
    op.drop_table("password_reset_tokens")
    op.drop_table("refresh_tokens")
    op.drop_table("owner_profiles")
    op.drop_table("users")

    # Drop functions
    op.execute("DROP FUNCTION IF EXISTS fn_audit_logs_append_only();")
    op.execute("DROP FUNCTION IF EXISTS fn_validate_deposit_transaction();")
    op.execute("DROP FUNCTION IF EXISTS fn_get_deposit_balance(UUID);")
    op.execute("DROP FUNCTION IF EXISTS fn_validate_payment_refund();")
    op.execute("DROP FUNCTION IF EXISTS fn_void_payment_reverse_allocations();")
    op.execute("DROP FUNCTION IF EXISTS fn_sync_payment_allocation();")
    op.execute("DROP FUNCTION IF EXISTS fn_prevent_completed_payment_delete();")
    op.execute("DROP FUNCTION IF EXISTS fn_validate_allocation_booking();")
    op.execute("DROP FUNCTION IF EXISTS fn_require_approved_owner();")
    op.execute("DROP FUNCTION IF EXISTS app_is_super_admin();")
    op.execute("DROP FUNCTION IF EXISTS app_current_tenant_id();")
    op.execute("DROP FUNCTION IF EXISTS app_current_owner_id();")
    op.execute("DROP FUNCTION IF EXISTS app_current_user_id();")
    op.execute("DROP FUNCTION IF EXISTS app_current_role();")
    op.execute("DROP FUNCTION IF EXISTS fn_set_updated_at();")
