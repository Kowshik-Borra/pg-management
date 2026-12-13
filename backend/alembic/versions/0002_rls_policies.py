"""Enable and FORCE PostgreSQL Row-Level Security (RLS) and configure app role grants.

Revision ID: 0002_rls_policies
Revises: 0001_initial_schema
Create Date: 2026-12-09 14:20:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002_rls_policies"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RLS_TABLES = [
    "owner_profiles",
    "pg_properties",
    "property_images",
    "buildings",
    "floors",
    "rooms",
    "beds",
    "tenants",
    "bookings",
    "bed_allocations",
    "rent_invoices",
    "rent_payments",
    "payment_allocations",
    "payment_refunds",
    "deposits",
    "deposit_transactions",
    "expenses",
    "complaints",
    "complaint_updates",
    "announcements",
    "notifications",
    "audit_logs",
]


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pgconnect_app') THEN
                RAISE EXCEPTION 'Role pgconnect_app does not exist. Create it first in Stage 1.';
            END IF;
        END
        $$;
        """
    )
    op.execute("ALTER ROLE pgconnect_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;")
    op.execute("GRANT USAGE ON SCHEMA public TO pgconnect_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO pgconnect_app;")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pgconnect_app;")
    op.execute("GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO pgconnect_app;")
    op.execute("REVOKE UPDATE, DELETE ON audit_logs FROM pgconnect_app;")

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
    op.execute("GRANT EXECUTE ON FUNCTION app_tenant_has_property_access(UUID) TO pgconnect_app;")

    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")

    # 1. owner_profiles
    op.execute("CREATE POLICY p_owner_profiles_super_admin ON owner_profiles FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_owner_profiles_self ON owner_profiles FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND (id = app_current_owner_id() OR user_id = app_current_user_id())) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND user_id = app_current_user_id());"
    )

    # 2. pg_properties
    op.execute("CREATE POLICY p_pg_properties_super_admin ON pg_properties FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_pg_properties_owner ON pg_properties FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute(
        "CREATE POLICY p_pg_properties_tenant_read ON pg_properties FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(id));"
    )

    # 3-7. Property hierarchy children (property_images, buildings, floors, rooms, beds)
    for table in ["property_images", "buildings", "floors", "rooms", "beds"]:
        op.execute(f"CREATE POLICY p_{table}_super_admin ON {table} FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
        op.execute(
            f"CREATE POLICY p_{table}_owner ON {table} FOR ALL "
            "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
            "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
        )
        op.execute(
            f"CREATE POLICY p_{table}_tenant_read ON {table} FOR SELECT "
            "USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));"
        )

    # 8. tenants
    op.execute("CREATE POLICY p_tenants_super_admin ON tenants FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_tenants_owner ON tenants FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute(
        "CREATE POLICY p_tenants_self_read ON tenants FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND (id = app_current_tenant_id() OR user_id = app_current_user_id()));"
    )

    # 9. bookings
    op.execute("CREATE POLICY p_bookings_super_admin ON bookings FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_bookings_owner ON bookings FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute("CREATE POLICY p_bookings_tenant_read ON bookings FOR SELECT USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")
    op.execute("CREATE POLICY p_bookings_tenant_insert ON bookings FOR INSERT WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")

    # 10-16. Tenant-readable financial & allocation tables
    for table in [
        "bed_allocations",
        "rent_invoices",
        "rent_payments",
        "payment_allocations",
        "payment_refunds",
        "deposits",
        "deposit_transactions",
    ]:
        op.execute(f"CREATE POLICY p_{table}_super_admin ON {table} FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
        op.execute(
            f"CREATE POLICY p_{table}_owner ON {table} FOR ALL "
            "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
            "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
        )
        op.execute(
            f"CREATE POLICY p_{table}_tenant_read ON {table} FOR SELECT "
            "USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());"
        )

    # 17. expenses (owner-only + super_admin)
    op.execute("CREATE POLICY p_expenses_super_admin ON expenses FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_expenses_owner ON expenses FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )

    # 18. complaints
    op.execute("CREATE POLICY p_complaints_super_admin ON complaints FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_complaints_owner ON complaints FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute("CREATE POLICY p_complaints_tenant_read ON complaints FOR SELECT USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")
    op.execute("CREATE POLICY p_complaints_tenant_insert ON complaints FOR INSERT WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")

    # 19. complaint_updates
    op.execute("CREATE POLICY p_complaint_updates_super_admin ON complaint_updates FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_complaint_updates_owner ON complaint_updates FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute(
        "CREATE POLICY p_complaint_updates_tenant_read ON complaint_updates FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM complaints c WHERE c.id = complaint_updates.complaint_id AND c.tenant_id = app_current_tenant_id()"
        "));"
    )

    # 20. announcements
    op.execute("CREATE POLICY p_announcements_super_admin ON announcements FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_announcements_owner ON announcements FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute(
        "CREATE POLICY p_announcements_tenant_read ON announcements FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM bed_allocations ba WHERE ba.property_id = announcements.property_id "
        "AND ba.tenant_id = app_current_tenant_id() AND ba.status IN ('RESERVED', 'ACTIVE')"
        "));"
    )

    # 21. notifications
    op.execute("CREATE POLICY p_notifications_super_admin ON notifications FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute("CREATE POLICY p_notifications_user_read_update ON notifications FOR SELECT USING (user_id = app_current_user_id());")
    op.execute(
        "CREATE POLICY p_notifications_user_mark_read ON notifications FOR UPDATE "
        "USING (user_id = app_current_user_id()) WITH CHECK (user_id = app_current_user_id());"
    )
    op.execute(
        "CREATE POLICY p_notifications_owner ON notifications FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )

    # 22. audit_logs
    op.execute("CREATE POLICY p_audit_logs_super_admin_select ON audit_logs FOR SELECT USING (app_is_super_admin());")
    op.execute("CREATE POLICY p_audit_logs_owner_select ON audit_logs FOR SELECT USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());")
    op.execute(
        "CREATE POLICY p_audit_logs_insert ON audit_logs FOR INSERT WITH CHECK ("
        "app_is_super_admin() OR "
        "(app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) OR "
        "(app_current_role() = 'TENANT' AND actor_user_id = app_current_user_id())"
        ");"
    )


def downgrade() -> None:
    policies_by_table = {
        "owner_profiles": ["p_owner_profiles_super_admin", "p_owner_profiles_self"],
        "pg_properties": ["p_pg_properties_super_admin", "p_pg_properties_owner", "p_pg_properties_tenant_read"],
        "property_images": ["p_property_images_super_admin", "p_property_images_owner", "p_property_images_tenant_read"],
        "buildings": ["p_buildings_super_admin", "p_buildings_owner", "p_buildings_tenant_read"],
        "floors": ["p_floors_super_admin", "p_floors_owner", "p_floors_tenant_read"],
        "rooms": ["p_rooms_super_admin", "p_rooms_owner", "p_rooms_tenant_read"],
        "beds": ["p_beds_super_admin", "p_beds_owner", "p_beds_tenant_read"],
        "tenants": ["p_tenants_super_admin", "p_tenants_owner", "p_tenants_self_read"],
        "bookings": ["p_bookings_super_admin", "p_bookings_owner", "p_bookings_tenant_read", "p_bookings_tenant_insert"],
        "bed_allocations": ["p_bed_allocations_super_admin", "p_bed_allocations_owner", "p_bed_allocations_tenant_read"],
        "rent_invoices": ["p_rent_invoices_super_admin", "p_rent_invoices_owner", "p_rent_invoices_tenant_read"],
        "rent_payments": ["p_rent_payments_super_admin", "p_rent_payments_owner", "p_rent_payments_tenant_read"],
        "payment_allocations": ["p_payment_allocations_super_admin", "p_payment_allocations_owner", "p_payment_allocations_tenant_read"],
        "payment_refunds": ["p_payment_refunds_super_admin", "p_payment_refunds_owner", "p_payment_refunds_tenant_read"],
        "deposits": ["p_deposits_super_admin", "p_deposits_owner", "p_deposits_tenant_read"],
        "deposit_transactions": ["p_deposit_transactions_super_admin", "p_deposit_transactions_owner", "p_deposit_transactions_tenant_read"],
        "expenses": ["p_expenses_super_admin", "p_expenses_owner"],
        "complaints": ["p_complaints_super_admin", "p_complaints_owner", "p_complaints_tenant_read", "p_complaints_tenant_insert"],
        "complaint_updates": ["p_complaint_updates_super_admin", "p_complaint_updates_owner", "p_complaint_updates_tenant_read"],
        "announcements": ["p_announcements_super_admin", "p_announcements_owner", "p_announcements_tenant_read"],
        "notifications": ["p_notifications_super_admin", "p_notifications_user_read_update", "p_notifications_user_mark_read", "p_notifications_owner"],
        "audit_logs": ["p_audit_logs_super_admin_select", "p_audit_logs_owner_select", "p_audit_logs_insert"],
    }

    for table, policies in policies_by_table.items():
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP FUNCTION IF EXISTS app_tenant_has_property_access(UUID);")
