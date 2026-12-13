-- Stage 5 (SQL Reference): PostgreSQL Row-Level Security (RLS) & Role Permissions
-- The application role `pgconnect_app` MUST be NOSUPERUSER NOBYPASSRLS.

-- Ensure pgconnect_app exists (safe idempotent check when run as superuser).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pgconnect_app') THEN
        RAISE EXCEPTION 'Role pgconnect_app does not exist. Create it first in Stage 1.';
    END IF;
END
$$;

ALTER ROLE pgconnect_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;

GRANT USAGE ON SCHEMA public TO pgconnect_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO pgconnect_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO pgconnect_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO pgconnect_app;

-- Audit logs are append-only for application users.
REVOKE UPDATE, DELETE ON audit_logs FROM pgconnect_app;

-- Helper: returns TRUE if the current TENANT has a booking or allocation at the given property.
CREATE OR REPLACE FUNCTION app_tenant_has_property_access(p_property_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM bed_allocations ba
        WHERE ba.property_id = p_property_id
          AND ba.tenant_id = app_current_tenant_id()
          AND ba.status IN ('RESERVED', 'ACTIVE')
    )
    OR EXISTS (
        SELECT 1
        FROM bookings bk
        WHERE bk.property_id = p_property_id
          AND bk.tenant_id = app_current_tenant_id()
          AND bk.status IN ('PENDING', 'APPROVED')
    );
$$;

-- Enable and FORCE RLS on owner- and tenant-scoped tables.
ALTER TABLE owner_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE owner_profiles FORCE ROW LEVEL SECURITY;

ALTER TABLE pg_properties ENABLE ROW LEVEL SECURITY;
ALTER TABLE pg_properties FORCE ROW LEVEL SECURITY;

ALTER TABLE property_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE property_images FORCE ROW LEVEL SECURITY;

ALTER TABLE buildings ENABLE ROW LEVEL SECURITY;
ALTER TABLE buildings FORCE ROW LEVEL SECURITY;

ALTER TABLE floors ENABLE ROW LEVEL SECURITY;
ALTER TABLE floors FORCE ROW LEVEL SECURITY;

ALTER TABLE rooms ENABLE ROW LEVEL SECURITY;
ALTER TABLE rooms FORCE ROW LEVEL SECURITY;

ALTER TABLE beds ENABLE ROW LEVEL SECURITY;
ALTER TABLE beds FORCE ROW LEVEL SECURITY;

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;

ALTER TABLE bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE bookings FORCE ROW LEVEL SECURITY;

ALTER TABLE bed_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE bed_allocations FORCE ROW LEVEL SECURITY;

ALTER TABLE rent_invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE rent_invoices FORCE ROW LEVEL SECURITY;

ALTER TABLE rent_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE rent_payments FORCE ROW LEVEL SECURITY;

ALTER TABLE payment_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE payment_allocations FORCE ROW LEVEL SECURITY;

ALTER TABLE payment_refunds ENABLE ROW LEVEL SECURITY;
ALTER TABLE payment_refunds FORCE ROW LEVEL SECURITY;

ALTER TABLE deposits ENABLE ROW LEVEL SECURITY;
ALTER TABLE deposits FORCE ROW LEVEL SECURITY;

ALTER TABLE deposit_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE deposit_transactions FORCE ROW LEVEL SECURITY;

ALTER TABLE expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE expenses FORCE ROW LEVEL SECURITY;

ALTER TABLE complaints ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaints FORCE ROW LEVEL SECURITY;

ALTER TABLE complaint_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE complaint_updates FORCE ROW LEVEL SECURITY;

ALTER TABLE announcements ENABLE ROW LEVEL SECURITY;
ALTER TABLE announcements FORCE ROW LEVEL SECURITY;

ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications FORCE ROW LEVEL SECURITY;

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

-- 1. owner_profiles
CREATE POLICY p_owner_profiles_super_admin ON owner_profiles
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_owner_profiles_self ON owner_profiles
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND (id = app_current_owner_id() OR user_id = app_current_user_id()))
    WITH CHECK (app_current_role() = 'PG_OWNER' AND user_id = app_current_user_id());

-- 2. pg_properties
CREATE POLICY p_pg_properties_super_admin ON pg_properties
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_pg_properties_owner ON pg_properties
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_pg_properties_tenant_read ON pg_properties
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(id));

-- 3. property_images
CREATE POLICY p_property_images_super_admin ON property_images
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_property_images_owner ON property_images
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_property_images_tenant_read ON property_images
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));

-- 4. buildings
CREATE POLICY p_buildings_super_admin ON buildings
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_buildings_owner ON buildings
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_buildings_tenant_read ON buildings
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));

-- 5. floors
CREATE POLICY p_floors_super_admin ON floors
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_floors_owner ON floors
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_floors_tenant_read ON floors
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));

-- 6. rooms
CREATE POLICY p_rooms_super_admin ON rooms
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_rooms_owner ON rooms
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_rooms_tenant_read ON rooms
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));

-- 7. beds
CREATE POLICY p_beds_super_admin ON beds
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_beds_owner ON beds
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_beds_tenant_read ON beds
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND app_tenant_has_property_access(property_id));

-- 8. tenants
CREATE POLICY p_tenants_super_admin ON tenants
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_tenants_owner ON tenants
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_tenants_self_read ON tenants
    FOR SELECT
    USING (
        app_current_role() = 'TENANT'
        AND (id = app_current_tenant_id() OR user_id = app_current_user_id())
    );

-- 9. bookings
CREATE POLICY p_bookings_super_admin ON bookings
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_bookings_owner ON bookings
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_bookings_tenant_read ON bookings
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());
CREATE POLICY p_bookings_tenant_insert ON bookings
    FOR INSERT
    WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 10. bed_allocations
CREATE POLICY p_bed_allocations_super_admin ON bed_allocations
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_bed_allocations_owner ON bed_allocations
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_bed_allocations_tenant_read ON bed_allocations
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 11. rent_invoices
CREATE POLICY p_rent_invoices_super_admin ON rent_invoices
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_rent_invoices_owner ON rent_invoices
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_rent_invoices_tenant_read ON rent_invoices
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 12. rent_payments
CREATE POLICY p_rent_payments_super_admin ON rent_payments
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_rent_payments_owner ON rent_payments
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_rent_payments_tenant_read ON rent_payments
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 13. payment_allocations
CREATE POLICY p_payment_allocations_super_admin ON payment_allocations
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_payment_allocations_owner ON payment_allocations
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_payment_allocations_tenant_read ON payment_allocations
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 14. payment_refunds
CREATE POLICY p_payment_refunds_super_admin ON payment_refunds
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_payment_refunds_owner ON payment_refunds
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_payment_refunds_tenant_read ON payment_refunds
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 15. deposits
CREATE POLICY p_deposits_super_admin ON deposits
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_deposits_owner ON deposits
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_deposits_tenant_read ON deposits
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 16. deposit_transactions
CREATE POLICY p_deposit_transactions_super_admin ON deposit_transactions
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_deposit_transactions_owner ON deposit_transactions
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_deposit_transactions_tenant_read ON deposit_transactions
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 17. expenses (owner-only + super_admin; tenants have no access)
CREATE POLICY p_expenses_super_admin ON expenses
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_expenses_owner ON expenses
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());

-- 18. complaints
CREATE POLICY p_complaints_super_admin ON complaints
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_complaints_owner ON complaints
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_complaints_tenant_read ON complaints
    FOR SELECT
    USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());
CREATE POLICY p_complaints_tenant_insert ON complaints
    FOR INSERT
    WITH CHECK (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());

-- 19. complaint_updates
CREATE POLICY p_complaint_updates_super_admin ON complaint_updates
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_complaint_updates_owner ON complaint_updates
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_complaint_updates_tenant_read ON complaint_updates
    FOR SELECT
    USING (
        app_current_role() = 'TENANT'
        AND EXISTS (
            SELECT 1 FROM complaints c
            WHERE c.id = complaint_updates.complaint_id
              AND c.tenant_id = app_current_tenant_id()
        )
    );

-- 20. announcements
CREATE POLICY p_announcements_super_admin ON announcements
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_announcements_owner ON announcements
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_announcements_tenant_read ON announcements
    FOR SELECT
    USING (
        app_current_role() = 'TENANT'
        AND EXISTS (
            SELECT 1 FROM bed_allocations ba
            WHERE ba.property_id = announcements.property_id
              AND ba.tenant_id = app_current_tenant_id()
              AND ba.status IN ('RESERVED', 'ACTIVE')
        )
    );

-- 21. notifications
CREATE POLICY p_notifications_super_admin ON notifications
    FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());
CREATE POLICY p_notifications_user_read_update ON notifications
    FOR SELECT
    USING (user_id = app_current_user_id());
CREATE POLICY p_notifications_user_mark_read ON notifications
    FOR UPDATE
    USING (user_id = app_current_user_id())
    WITH CHECK (user_id = app_current_user_id());
CREATE POLICY p_notifications_owner ON notifications
    FOR ALL
    USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
    WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());

-- 22. audit_logs (append-only; owners see own logs, super_admin sees all)
CREATE POLICY p_audit_logs_super_admin_select ON audit_logs
    FOR SELECT USING (app_is_super_admin());
CREATE POLICY p_audit_logs_owner_select ON audit_logs
    FOR SELECT USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());
CREATE POLICY p_audit_logs_insert ON audit_logs
    FOR INSERT
    WITH CHECK (
        app_is_super_admin()
        OR (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id())
        OR (app_current_role() = 'TENANT' AND actor_user_id = app_current_user_id())
    );
