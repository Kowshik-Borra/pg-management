"""Phase 3 discovery schema: property_listings, property_amenities, PUBLIC RLS policies, and safe availability check.

Revision ID: 0007_discovery_listings
Revises: 0006_phase5_financials
Create Date: 2026-12-13 12:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_discovery_listings"
down_revision: Union[str, Sequence[str], None] = "0006_phase5_financials"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "property_listings",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tagline", sa.String(length=250), nullable=True),
        sa.Column("locality", sa.String(length=150), nullable=True),
        sa.Column("food_availability", sa.String(length=20), server_default=sa.text("'NOT_AVAILABLE'"), nullable=False),
        sa.Column("food_monthly_charge", sa.Numeric(precision=12, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "food_availability IN ('INCLUDED', 'OPTIONAL', 'NOT_AVAILABLE')",
            name="ck_property_listings_food_availability",
        ),
        sa.CheckConstraint("food_monthly_charge >= 0", name="ck_property_listings_food_charge"),
        sa.ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_property_listings_property",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_property_listings"),
        sa.UniqueConstraint("property_id", name="uq_property_listings_property_id"),
    )
    op.create_index("ix_property_listings_owner_id", "property_listings", ["owner_id"], unique=False)
    op.create_index(
        "ix_property_listings_published_locality",
        "property_listings",
        ["is_published", "locality"],
        unique=False,
    )

    op.create_table(
        "property_amenities",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=50), server_default=sa.text("'GENERAL'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "category IN ('GENERAL', 'ROOM', 'SECURITY', 'DINING', 'CONNECTIVITY', 'OTHER')",
            name="ck_property_amenities_category",
        ),
        sa.ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_property_amenities_property",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_property_amenities"),
        sa.UniqueConstraint("property_id", "code", name="uq_property_amenities_property_code"),
    )
    op.create_index("ix_property_amenities_owner_property", "property_amenities", ["owner_id", "property_id"], unique=False)
    op.create_index("ix_property_amenities_code", "property_amenities", ["code"], unique=False)

    # Security definer helpers for scoped anonymous public discovery without exposing owner_profiles or bed_allocations.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_is_property_publicly_listed(p_property_id UUID)
        RETURNS BOOLEAN
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT EXISTS (
                SELECT 1
                FROM property_listings pl
                JOIN pg_properties p ON p.id = pl.property_id AND p.owner_id = pl.owner_id
                JOIN owner_profiles op ON op.id = p.owner_id
                WHERE pl.property_id = p_property_id
                  AND pl.is_published = TRUE
                  AND p.status = 'ACTIVE'
                  AND p.is_active = TRUE
                  AND op.approval_status = 'APPROVED'
            );
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION app_is_property_publicly_listed(UUID) TO pgconnect_app;")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_public_is_bed_available(
            p_bed_id UUID,
            p_start_date DATE,
            p_end_date DATE DEFAULT NULL
        ) RETURNS BOOLEAN
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT EXISTS (
                SELECT 1
                FROM beds b
                JOIN rooms r ON r.id = b.room_id AND r.owner_id = b.owner_id
                WHERE b.id = p_bed_id
                  AND b.is_active = TRUE
                  AND r.is_active = TRUE
                  AND b.status <> 'MAINTENANCE'
                  AND app_is_property_publicly_listed(b.property_id)
                  AND NOT EXISTS (
                      SELECT 1
                      FROM bed_allocations ba
                      WHERE ba.bed_id = b.id
                        AND ba.status IN ('RESERVED', 'ACTIVE')
                        AND daterange(ba.start_date, ba.end_date, '[)') && daterange(p_start_date, p_end_date, '[)')
                  )
            );
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION app_public_is_bed_available(UUID, DATE, DATE) TO pgconnect_app;")

    # Grants and FORCE RLS for new tables
    for tbl in ("property_listings", "property_amenities"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tbl} TO pgconnect_app;")
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"CREATE POLICY p_{tbl}_super_admin ON {tbl} FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
        op.execute(
            f"CREATE POLICY p_{tbl}_owner ON {tbl} FOR ALL "
            "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
            "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
        )
        op.execute(
            f"CREATE POLICY p_{tbl}_public_read ON {tbl} FOR SELECT "
            "USING (app_current_role() = 'PUBLIC' AND app_is_property_publicly_listed(property_id));"
        )

    # Scoped PUBLIC read policies on existing public-display tables (never tenants, bookings, allocations, or finance).
    op.execute(
        "CREATE POLICY p_pg_properties_public_read ON pg_properties FOR SELECT "
        "USING (app_current_role() = 'PUBLIC' AND app_is_property_publicly_listed(id));"
    )
    for tbl in ("property_images", "buildings", "floors", "rooms", "beds"):
        op.execute(
            f"CREATE POLICY p_{tbl}_public_read ON {tbl} FOR SELECT "
            "USING (app_current_role() = 'PUBLIC' AND app_is_property_publicly_listed(property_id));"
        )


def downgrade() -> None:
    for tbl in ("beds", "rooms", "floors", "buildings", "property_images"):
        op.execute(f"DROP POLICY IF EXISTS p_{tbl}_public_read ON {tbl};")
    op.execute("DROP POLICY IF EXISTS p_pg_properties_public_read ON pg_properties;")

    op.drop_index("ix_property_amenities_code", table_name="property_amenities")
    op.drop_index("ix_property_amenities_owner_property", table_name="property_amenities")
    op.drop_table("property_amenities")

    op.drop_index("ix_property_listings_published_locality", table_name="property_listings")
    op.drop_index("ix_property_listings_owner_id", table_name="property_listings")
    op.drop_table("property_listings")

    op.execute("DROP FUNCTION IF EXISTS app_public_is_bed_available(UUID, DATE, DATE);")
    op.execute("DROP FUNCTION IF EXISTS app_is_property_publicly_listed(UUID);")
