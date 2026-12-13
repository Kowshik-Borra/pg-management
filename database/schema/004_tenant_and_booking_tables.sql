-- Stage 2: Tenant Management, Bookings & Bed Allocations (11 - 13)

-- 11. tenants
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES owner_profiles(id) ON DELETE RESTRICT,
    user_id UUID UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255),
    phone VARCHAR(20) NOT NULL,
    emergency_contact_name VARCHAR(150),
    emergency_contact_phone VARCHAR(20),
    id_proof_type VARCHAR(50),
    id_proof_number VARCHAR(100),
    date_of_birth DATE,
    occupation VARCHAR(120),
    permanent_address TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'PROSPECT',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_tenants_status CHECK (status IN ('PROSPECT', 'ACTIVE', 'FORMER', 'BLACKLISTED')),
    CONSTRAINT uq_tenants_id_owner UNIQUE (id, owner_id),
    CONSTRAINT uq_tenants_owner_phone UNIQUE (owner_id, phone)
);

CREATE INDEX ix_tenants_owner_status ON tenants (owner_id, status);

CREATE TRIGGER trg_tenants_updated_at
    BEFORE UPDATE ON tenants
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 12. bookings
CREATE TABLE bookings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    preferred_room_id UUID,
    preferred_bed_id UUID,
    requested_start_date DATE NOT NULL,
    requested_end_date DATE,
    agreed_monthly_rent NUMERIC(12, 2) NOT NULL,
    agreed_deposit NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_bookings_dates CHECK (requested_end_date IS NULL OR requested_end_date > requested_start_date),
    CONSTRAINT ck_bookings_rent CHECK (agreed_monthly_rent >= 0),
    CONSTRAINT ck_bookings_deposit CHECK (agreed_deposit >= 0),
    CONSTRAINT ck_bookings_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED', 'EXPIRED')),
    CONSTRAINT uq_bookings_id_owner_property UNIQUE (id, owner_id, property_id),
    CONSTRAINT fk_bookings_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_tenant
        FOREIGN KEY (tenant_id, owner_id)
        REFERENCES tenants(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_preferred_room
        FOREIGN KEY (preferred_room_id, owner_id, property_id)
        REFERENCES rooms(id, owner_id, property_id)
        ON DELETE SET NULL,
    CONSTRAINT fk_bookings_preferred_bed
        FOREIGN KEY (preferred_bed_id, owner_id, property_id)
        REFERENCES beds(id, owner_id, property_id)
        ON DELETE SET NULL
);

CREATE INDEX ix_bookings_owner_property_status ON bookings (owner_id, property_id, status);
CREATE INDEX ix_bookings_tenant_id ON bookings (tenant_id);

CREATE TRIGGER trg_bookings_updated_at
    BEFORE UPDATE ON bookings
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 13. bed_allocations
CREATE TABLE bed_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    bed_id UUID NOT NULL,
    booking_id UUID,
    start_date DATE NOT NULL,
    end_date DATE,
    monthly_rent NUMERIC(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'RESERVED',
    checked_in_at TIMESTAMPTZ,
    checked_in_by UUID REFERENCES users(id) ON DELETE SET NULL,
    checked_out_at TIMESTAMPTZ,
    checked_out_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_bed_allocations_dates CHECK (end_date IS NULL OR end_date > start_date),
    CONSTRAINT ck_bed_allocations_rent CHECK (monthly_rent >= 0),
    CONSTRAINT ck_bed_allocations_status CHECK (status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CANCELLED')),
    -- Active Stay requires owner-confirmed check-in.
    CONSTRAINT ck_bed_allocations_checkin_required
        CHECK (status <> 'ACTIVE' OR (checked_in_at IS NOT NULL AND checked_in_by IS NOT NULL)),
    -- Check-out closes the allocation with an explicit end_date.
    CONSTRAINT ck_bed_allocations_checkout_required
        CHECK (status <> 'CHECKED_OUT' OR (checked_out_at IS NOT NULL AND end_date IS NOT NULL)),
    CONSTRAINT uq_bed_allocations_id_owner_property_tenant UNIQUE (id, owner_id, property_id, tenant_id),
    CONSTRAINT fk_bed_allocations_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_bed_allocations_tenant
        FOREIGN KEY (tenant_id, owner_id)
        REFERENCES tenants(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_bed_allocations_bed
        FOREIGN KEY (bed_id, owner_id, property_id)
        REFERENCES beds(id, owner_id, property_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_bed_allocations_booking
        FOREIGN KEY (booking_id, owner_id, property_id)
        REFERENCES bookings(id, owner_id, property_id)
        ON DELETE RESTRICT,
    -- Prevent overlapping RESERVED or ACTIVE allocations for the same bed using half-open [start_date, end_date).
    CONSTRAINT excl_bed_allocations_no_overlap
        EXCLUDE USING gist (
            bed_id WITH =,
            daterange(start_date, end_date, '[)') WITH &&
        )
        WHERE (status IN ('RESERVED', 'ACTIVE'))
);

CREATE INDEX ix_bed_allocations_owner_property_status ON bed_allocations (owner_id, property_id, status);
CREATE INDEX ix_bed_allocations_tenant_id ON bed_allocations (tenant_id);
CREATE INDEX ix_bed_allocations_bed_id ON bed_allocations (bed_id);

-- Enforce that any linked booking must be APPROVED before creating an allocation.
CREATE OR REPLACE FUNCTION fn_validate_allocation_booking()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_booking_status VARCHAR(20);
BEGIN
    IF NEW.booking_id IS NOT NULL THEN
        SELECT status INTO v_booking_status
        FROM bookings
        WHERE id = NEW.booking_id;

        IF v_booking_status IS DISTINCT FROM 'APPROVED' THEN
            RAISE EXCEPTION 'Booking % must be APPROVED to create a bed allocation (current status: %)',
                NEW.booking_id, COALESCE(v_booking_status, 'MISSING')
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_bed_allocations_validate_booking
    BEFORE INSERT ON bed_allocations
    FOR EACH ROW
    EXECUTE FUNCTION fn_validate_allocation_booking();

CREATE TRIGGER trg_bed_allocations_updated_at
    BEFORE UPDATE ON bed_allocations
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();
