-- Development seed script (run as superuser/schema owner after applying schema or Alembic head).
-- Password hashes are placeholder bcrypt strings for local development only.

INSERT INTO users (id, email, password_hash, full_name, phone, role, is_active, is_verified)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'admin@pgconnect.local', '$2b$12$devplaceholderhashadmin0000000000000000000000000000000', 'Platform Super Admin', '+919000000001', 'SUPER_ADMIN', TRUE, TRUE),
    ('22222222-2222-2222-2222-222222222222', 'owner1@pgconnect.local', '$2b$12$devplaceholderhashowner100000000000000000000000000000', 'Ramesh Kumar', '+919000000002', 'PG_OWNER', TRUE, TRUE),
    ('33333333-3333-3333-3333-333333333333', 'tenant1@pgconnect.local', '$2b$12$devplaceholderhashtenant10000000000000000000000000000', 'Arjun Mehta', '+919000000003', 'TENANT', TRUE, TRUE)
ON CONFLICT (id) DO NOTHING;

INSERT INTO owner_profiles (id, user_id, business_name, city, state, pincode, approval_status, approved_by, approved_at)
VALUES
    ('aaaa1111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222', 'GreenStay PG Homes', 'Bengaluru', 'Karnataka', '560001', 'APPROVED', '11111111-1111-1111-1111-111111111111', now())
ON CONFLICT (id) DO NOTHING;

INSERT INTO pg_properties (id, owner_id, name, slug, property_type, address_line1, city, state, pincode)
VALUES
    ('bbbb1111-1111-1111-1111-111111111111', 'aaaa1111-1111-1111-1111-111111111111', 'GreenStay Koramangala', 'greenstay-koramangala', 'CO_LIVING', '12th Main Road, Koramangala', 'Bengaluru', 'Karnataka', '560034')
ON CONFLICT (id) DO NOTHING;

INSERT INTO buildings (id, owner_id, property_id, name, code)
VALUES
    ('cccc1111-1111-1111-1111-111111111111', 'aaaa1111-1111-1111-1111-111111111111', 'bbbb1111-1111-1111-1111-111111111111', 'Block A', 'BLK-A')
ON CONFLICT (id) DO NOTHING;

INSERT INTO floors (id, owner_id, property_id, building_id, floor_number, name)
VALUES
    ('dddd1111-1111-1111-1111-111111111111', 'aaaa1111-1111-1111-1111-111111111111', 'bbbb1111-1111-1111-1111-111111111111', 'cccc1111-1111-1111-1111-111111111111', 1, 'First Floor')
ON CONFLICT (id) DO NOTHING;

INSERT INTO rooms (id, owner_id, property_id, floor_id, room_number, room_type, capacity, monthly_rent, security_deposit)
VALUES
    ('eeee1111-1111-1111-1111-111111111111', 'aaaa1111-1111-1111-1111-111111111111', 'bbbb1111-1111-1111-1111-111111111111', 'dddd1111-1111-1111-1111-111111111111', '101', 'DOUBLE', 2, 12000.00, 20000.00)
ON CONFLICT (id) DO NOTHING;

INSERT INTO beds (id, owner_id, property_id, room_id, bed_number, monthly_rent, status)
VALUES
    ('ffff1111-1111-1111-1111-111111111111', 'aaaa1111-1111-1111-1111-111111111111', 'bbbb1111-1111-1111-1111-111111111111', 'eeee1111-1111-1111-1111-111111111111', '101-A', 12000.00, 'AVAILABLE'),
    ('ffff2222-2222-2222-2222-222222222222', 'aaaa1111-1111-1111-1111-111111111111', 'bbbb1111-1111-1111-1111-111111111111', 'eeee1111-1111-1111-1111-111111111111', '101-B', 12000.00, 'AVAILABLE')
ON CONFLICT (id) DO NOTHING;
