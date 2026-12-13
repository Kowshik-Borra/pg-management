-- Stage 2: Property Hierarchy Tables (5 - 10)
-- Hierarchy: Property -> Building -> Floor -> Room -> Bed
-- Composite keys (id, owner_id, property_id) enforce tenant isolation at the FK layer.

-- Business Rule: A PG owner must be approved before managing properties.
CREATE OR REPLACE FUNCTION fn_require_approved_owner()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    SELECT approval_status INTO v_status
    FROM owner_profiles
    WHERE id = NEW.owner_id;

    IF v_status IS DISTINCT FROM 'APPROVED' THEN
        RAISE EXCEPTION 'Owner % must be APPROVED before managing properties (current status: %)',
            NEW.owner_id, COALESCE(v_status, 'MISSING')
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

-- 5. pg_properties
CREATE TABLE pg_properties (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES owner_profiles(id) ON DELETE RESTRICT,
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(220) NOT NULL UNIQUE,
    property_type VARCHAR(20) NOT NULL DEFAULT 'CO_LIVING',
    description TEXT,
    address_line1 TEXT NOT NULL,
    address_line2 TEXT,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    pincode VARCHAR(15) NOT NULL,
    latitude NUMERIC(9, 6),
    longitude NUMERIC(9, 6),
    amenities JSONB NOT NULL DEFAULT '[]'::jsonb,
    house_rules JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_pg_properties_type CHECK (property_type IN ('MENS', 'WOMENS', 'CO_LIVING')),
    CONSTRAINT uq_pg_properties_id_owner UNIQUE (id, owner_id)
);

CREATE INDEX ix_pg_properties_owner_id ON pg_properties (owner_id);
CREATE INDEX ix_pg_properties_city ON pg_properties (city);

CREATE TRIGGER trg_pg_properties_require_approved_owner
    BEFORE INSERT OR UPDATE OF owner_id ON pg_properties
    FOR EACH ROW
    EXECUTE FUNCTION fn_require_approved_owner();

CREATE TRIGGER trg_pg_properties_updated_at
    BEFORE UPDATE ON pg_properties
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 6. property_images
CREATE TABLE property_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    image_url TEXT NOT NULL,
    caption VARCHAR(255),
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_property_images_display_order CHECK (display_order >= 0),
    CONSTRAINT fk_property_images_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_property_images_property_id ON property_images (property_id);
CREATE UNIQUE INDEX uq_property_images_primary_per_property
    ON property_images (property_id)
    WHERE is_primary = TRUE;

-- 7. buildings
CREATE TABLE buildings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    name VARCHAR(120) NOT NULL,
    code VARCHAR(30),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_buildings_property_name UNIQUE (property_id, name),
    CONSTRAINT uq_buildings_id_owner_property UNIQUE (id, owner_id, property_id),
    CONSTRAINT fk_buildings_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_buildings_owner_property ON buildings (owner_id, property_id);

CREATE TRIGGER trg_buildings_updated_at
    BEFORE UPDATE ON buildings
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 8. floors
CREATE TABLE floors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    building_id UUID NOT NULL,
    floor_number INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_floors_building_number UNIQUE (building_id, floor_number),
    CONSTRAINT uq_floors_id_owner_property UNIQUE (id, owner_id, property_id),
    CONSTRAINT fk_floors_building
        FOREIGN KEY (building_id, owner_id, property_id)
        REFERENCES buildings(id, owner_id, property_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_floors_building_id ON floors (building_id);

CREATE TRIGGER trg_floors_updated_at
    BEFORE UPDATE ON floors
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 9. rooms
CREATE TABLE rooms (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    floor_id UUID NOT NULL,
    room_number VARCHAR(50) NOT NULL,
    room_type VARCHAR(30) NOT NULL DEFAULT 'SHARED',
    capacity INTEGER NOT NULL,
    monthly_rent NUMERIC(12, 2) NOT NULL,
    security_deposit NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    amenities JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_rooms_type CHECK (room_type IN ('SINGLE', 'DOUBLE', 'TRIPLE', 'FOUR_SHARING', 'SHARED', 'DORMITORY')),
    CONSTRAINT ck_rooms_capacity_positive CHECK (capacity > 0),
    CONSTRAINT ck_rooms_monthly_rent_non_negative CHECK (monthly_rent >= 0),
    CONSTRAINT ck_rooms_security_deposit_non_negative CHECK (security_deposit >= 0),
    CONSTRAINT uq_rooms_floor_room_number UNIQUE (floor_id, room_number),
    CONSTRAINT uq_rooms_id_owner_property UNIQUE (id, owner_id, property_id),
    CONSTRAINT fk_rooms_floor
        FOREIGN KEY (floor_id, owner_id, property_id)
        REFERENCES floors(id, owner_id, property_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_rooms_owner_property ON rooms (owner_id, property_id);

CREATE TRIGGER trg_rooms_updated_at
    BEFORE UPDATE ON rooms
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 10. beds
CREATE TABLE beds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    room_id UUID NOT NULL,
    bed_number VARCHAR(50) NOT NULL,
    monthly_rent NUMERIC(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_beds_monthly_rent_non_negative CHECK (monthly_rent >= 0),
    CONSTRAINT ck_beds_status CHECK (status IN ('AVAILABLE', 'RESERVED', 'OCCUPIED', 'MAINTENANCE')),
    CONSTRAINT uq_beds_room_bed_number UNIQUE (room_id, bed_number),
    CONSTRAINT uq_beds_id_owner_property UNIQUE (id, owner_id, property_id),
    CONSTRAINT fk_beds_room
        FOREIGN KEY (room_id, owner_id, property_id)
        REFERENCES rooms(id, owner_id, property_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_beds_owner_property_status ON beds (owner_id, property_id, status);

CREATE TRIGGER trg_beds_updated_at
    BEFORE UPDATE ON beds
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();
