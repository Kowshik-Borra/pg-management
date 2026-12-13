"""Phase 3 food menu schema: food_menus and food_menu_items with RLS.

Revision ID: 0008_food_menus
Revises: 0007_discovery_listings
Create Date: 2026-12-13 12:25:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_food_menus"
down_revision: Union[str, Sequence[str], None] = "0007_discovery_listings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "food_menus",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_food_menus_property",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_food_menus"),
        sa.UniqueConstraint("property_id", name="uq_food_menus_property_id"),
        sa.UniqueConstraint("id", "owner_id", "property_id", name="uq_food_menus_id_owner_prop"),
    )
    op.create_index("ix_food_menus_owner_id", "food_menus", ["owner_id"], unique=False)

    op.create_table(
        "food_menu_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("food_menu_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("meal_type", sa.String(length=20), nullable=False),
        sa.Column("item_description", sa.Text(), nullable=False),
        sa.Column("diet_type", sa.String(length=20), server_default=sa.text("'VEG'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("day_of_week BETWEEN 1 AND 7", name="ck_food_menu_items_day"),
        sa.CheckConstraint(
            "meal_type IN ('BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER')",
            name="ck_food_menu_items_meal_type",
        ),
        sa.CheckConstraint(
            "diet_type IN ('VEG', 'NON_VEG', 'VEG_AND_NON_VEG')",
            name="ck_food_menu_items_diet_type",
        ),
        sa.ForeignKeyConstraint(
            ["food_menu_id", "owner_id", "property_id"],
            ["food_menus.id", "food_menus.owner_id", "food_menus.property_id"],
            name="fk_food_menu_items_menu",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_food_menu_items"),
        sa.UniqueConstraint("food_menu_id", "day_of_week", "meal_type", name="uq_food_menu_items_slot"),
    )
    op.create_index("ix_food_menu_items_property_id", "food_menu_items", ["property_id"], unique=False)

    for tbl in ("food_menus", "food_menu_items"):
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
            f"CREATE POLICY p_{tbl}_tenant_read ON {tbl} FOR SELECT "
            "USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));"
        )

    op.execute(
        "CREATE POLICY p_food_menus_public_read ON food_menus FOR SELECT "
        "USING (app_current_role() = 'PUBLIC' AND is_published = TRUE AND app_is_property_publicly_listed(property_id));"
    )
    op.execute(
        "CREATE POLICY p_food_menu_items_public_read ON food_menu_items FOR SELECT "
        "USING (app_current_role() = 'PUBLIC' AND EXISTS ("
        "SELECT 1 FROM food_menus fm WHERE fm.id = food_menu_items.food_menu_id "
        "AND fm.is_published = TRUE AND app_is_property_publicly_listed(fm.property_id)"
        "));"
    )


def downgrade() -> None:
    op.drop_index("ix_food_menu_items_property_id", table_name="food_menu_items")
    op.drop_table("food_menu_items")
    op.drop_index("ix_food_menus_owner_id", table_name="food_menus")
    op.drop_table("food_menus")
