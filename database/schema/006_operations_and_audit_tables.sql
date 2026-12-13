-- Stage 2: Operations & Auditing Tables (21 - 25)

-- 21. complaints
CREATE TABLE complaints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    room_id UUID,
    category VARCHAR(50) NOT NULL,
    priority VARCHAR(20) NOT NULL DEFAULT 'MEDIUM',
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_complaints_category
        CHECK (category IN ('PLUMBING', 'ELECTRICAL', 'CLEANING', 'FOOD', 'WIFI', 'SECURITY', 'NOISE', 'OTHER')),
    CONSTRAINT ck_complaints_priority CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')),
    CONSTRAINT ck_complaints_status CHECK (status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')),
    CONSTRAINT uq_complaints_id_owner UNIQUE (id, owner_id),
    CONSTRAINT fk_complaints_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_complaints_tenant
        FOREIGN KEY (tenant_id, owner_id)
        REFERENCES tenants(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_complaints_room
        FOREIGN KEY (room_id, owner_id, property_id)
        REFERENCES rooms(id, owner_id, property_id)
        ON DELETE SET NULL
);

CREATE INDEX ix_complaints_owner_property_status ON complaints (owner_id, property_id, status);
CREATE INDEX ix_complaints_tenant_id ON complaints (tenant_id);

CREATE TRIGGER trg_complaints_updated_at
    BEFORE UPDATE ON complaints
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 22. complaint_updates
CREATE TABLE complaint_updates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    complaint_id UUID NOT NULL,
    updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
    old_status VARCHAR(20),
    new_status VARCHAR(20) NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_complaint_updates_new_status
        CHECK (new_status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')),
    CONSTRAINT fk_complaint_updates_complaint
        FOREIGN KEY (complaint_id, owner_id)
        REFERENCES complaints(id, owner_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_complaint_updates_complaint_id ON complaint_updates (complaint_id, created_at);

-- 23. announcements
CREATE TABLE announcements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    title VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_announcements_expiry CHECK (expires_at IS NULL OR expires_at > published_at),
    CONSTRAINT fk_announcements_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE CASCADE
);

CREATE INDEX ix_announcements_owner_property_pub ON announcements (owner_id, property_id, published_at);

CREATE TRIGGER trg_announcements_updated_at
    BEFORE UPDATE ON announcements
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 24. notifications
CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID REFERENCES owner_profiles(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notification_type VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_notifications_user_read ON notifications (user_id, is_read, created_at);

-- 25. audit_logs (append-only for normal application roles)
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID REFERENCES owner_profiles(id) ON DELETE SET NULL,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_role VARCHAR(20),
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(80) NOT NULL,
    entity_id UUID,
    old_values JSONB,
    new_values JSONB,
    ip_address VARCHAR(45),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ix_audit_logs_owner_created ON audit_logs (owner_id, created_at);
CREATE INDEX ix_audit_logs_entity ON audit_logs (entity_type, entity_id);

-- Enforce append-only behavior even if a role accidentally received UPDATE/DELETE.
CREATE OR REPLACE FUNCTION fn_audit_logs_append_only()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; % operations are prohibited', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

CREATE TRIGGER trg_audit_logs_append_only
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION fn_audit_logs_append_only();
