"""Phase 4 tenant-owner relationships: replace global tenants.user_id uniqueness with UNIQUE (owner_id, user_id) and multi-tenant user RLS.

Revision ID: 0011_tenant_owner_multi_rel
Revises: 0010_user_linked_inquiries
Create Date: 2026-12-15 12:55:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011_tenant_owner_multi_rel"
down_revision: Union[str, Sequence[str], None] = "0010_user_linked_inquiries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_tenants_user_id", "tenants", type_="unique")
    op.create_unique_constraint("uq_tenants_owner_user_id", "tenants", ["owner_id", "user_id"])
    op.create_index("ix_tenants_user_id", "tenants", ["user_id"], unique=False)

    # Multi-owner tenant RLS helper: grants access to any Tenant profile linked to app_current_user_id()
    # (or the active activation token's app_current_tenant_id() prior to user linking).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_user_owns_tenant(p_tenant_id UUID)
        RETURNS BOOLEAN
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT p_tenant_id IS NOT NULL AND (
                p_tenant_id = app_current_tenant_id()
                OR (
                    app_current_user_id() IS NOT NULL
                    AND EXISTS (
                        SELECT 1 FROM tenants t
                        WHERE t.id = p_tenant_id AND t.user_id = app_current_user_id()
                    )
                )
            );
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION app_user_owns_tenant(UUID) TO pgconnect_app;")

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app_tenant_has_property_access(p_property_id UUID)
        RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
            SELECT EXISTS (
                SELECT 1 FROM bed_allocations ba
                WHERE ba.property_id = p_property_id
                  AND app_user_owns_tenant(ba.tenant_id)
                  AND ba.status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CLOSED')
            )
            OR EXISTS (
                SELECT 1 FROM bookings bk
                WHERE bk.property_id = p_property_id
                  AND app_user_owns_tenant(bk.tenant_id)
                  AND bk.status IN ('PENDING', 'APPROVED', 'CONFIRMED')
            );
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION app_tenant_has_property_access(UUID) TO pgconnect_app;")

    # Refresh tenant-scoped RLS policies to evaluate app_user_owns_tenant(tenant_id).
    op.execute("DROP POLICY IF EXISTS p_tenants_self_read ON tenants;")
    op.execute(
        "CREATE POLICY p_tenants_self_read ON tenants FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND app_user_owns_tenant(id));"
    )

    op.execute("DROP POLICY IF EXISTS p_bookings_tenant_read ON bookings;")
    op.execute(
        "CREATE POLICY p_bookings_tenant_read ON bookings FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND app_user_owns_tenant(tenant_id));"
    )
    op.execute("DROP POLICY IF EXISTS p_bookings_tenant_insert ON bookings;")
    op.execute(
        "CREATE POLICY p_bookings_tenant_insert ON bookings FOR INSERT "
        "WITH CHECK (app_current_role() = 'TENANT' AND app_user_owns_tenant(tenant_id));"
    )

    for table in (
        "bed_allocations",
        "rent_invoices",
        "rent_payments",
        "payment_allocations",
        "payment_refunds",
        "deposits",
        "deposit_transactions",
    ):
        op.execute(f"DROP POLICY IF EXISTS p_{table}_tenant_read ON {table};")
        op.execute(
            f"CREATE POLICY p_{table}_tenant_read ON {table} FOR SELECT "
            "USING (app_current_role() = 'TENANT' AND app_user_owns_tenant(tenant_id));"
        )

    op.execute("DROP POLICY IF EXISTS p_complaints_tenant_read ON complaints;")
    op.execute(
        "CREATE POLICY p_complaints_tenant_read ON complaints FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND app_user_owns_tenant(tenant_id));"
    )
    op.execute("DROP POLICY IF EXISTS p_complaints_tenant_insert ON complaints;")
    op.execute(
        "CREATE POLICY p_complaints_tenant_insert ON complaints FOR INSERT "
        "WITH CHECK (app_current_role() = 'TENANT' AND app_user_owns_tenant(tenant_id));"
    )
    op.execute("DROP POLICY IF EXISTS p_complaint_updates_tenant_read ON complaint_updates;")
    op.execute(
        "CREATE POLICY p_complaint_updates_tenant_read ON complaint_updates FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM complaints c WHERE c.id = complaint_updates.complaint_id AND app_user_owns_tenant(c.tenant_id)"
        "));"
    )
    op.execute("DROP POLICY IF EXISTS p_announcements_tenant_read ON announcements;")
    op.execute(
        "CREATE POLICY p_announcements_tenant_read ON announcements FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM bed_allocations ba WHERE ba.property_id = announcements.property_id "
        "AND app_user_owns_tenant(ba.tenant_id) AND ba.status IN ('RESERVED', 'ACTIVE')"
        "));"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS p_announcements_tenant_read ON announcements;")
    op.execute(
        "CREATE POLICY p_announcements_tenant_read ON announcements FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM bed_allocations ba WHERE ba.property_id = announcements.property_id "
        "AND ba.tenant_id = app_current_tenant_id() AND ba.status IN ('RESERVED', 'ACTIVE')"
        "));"
    )
    op.execute("DROP POLICY IF EXISTS p_complaint_updates_tenant_read ON complaint_updates;")
    op.execute(
        "CREATE POLICY p_complaint_updates_tenant_read ON complaint_updates FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND EXISTS ("
        "SELECT 1 FROM complaints c WHERE c.id = complaint_updates.complaint_id AND c.tenant_id = app_current_tenant_id()"
        "));"
    )
    op.execute("DROP POLICY IF EXISTS p_complaints_tenant_insert ON complaints;")
    op.execute("CREATE POLICY p_complaints_tenant_insert ON complaints FOR INSERT WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")
    op.execute("DROP POLICY IF EXISTS p_complaints_tenant_read ON complaints;")
    op.execute("CREATE POLICY p_complaints_tenant_read ON complaints FOR SELECT USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")

    for table in (
        "bed_allocations",
        "rent_invoices",
        "rent_payments",
        "payment_allocations",
        "payment_refunds",
        "deposits",
        "deposit_transactions",
    ):
        op.execute(f"DROP POLICY IF EXISTS p_{table}_tenant_read ON {table};")
        op.execute(
            f"CREATE POLICY p_{table}_tenant_read ON {table} FOR SELECT "
            "USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());"
        )

    op.execute("DROP POLICY IF EXISTS p_bookings_tenant_insert ON bookings;")
    op.execute("CREATE POLICY p_bookings_tenant_insert ON bookings FOR INSERT WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")
    op.execute("DROP POLICY IF EXISTS p_bookings_tenant_read ON bookings;")
    op.execute("CREATE POLICY p_bookings_tenant_read ON bookings FOR SELECT USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());")

    op.execute("DROP POLICY IF EXISTS p_tenants_self_read ON tenants;")
    op.execute(
        "CREATE POLICY p_tenants_self_read ON tenants FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND (id = app_current_tenant_id() OR user_id = app_current_user_id()));"
    )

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
    op.execute("DROP FUNCTION IF EXISTS app_user_owns_tenant(UUID);")

    op.drop_index("ix_tenants_user_id", table_name="tenants")
    op.drop_constraint("uq_tenants_owner_user_id", "tenants", type_="unique")
    op.create_unique_constraint("uq_tenants_user_id", "tenants", ["user_id"])
