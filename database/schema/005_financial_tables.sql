-- Stage 2: Financial Management Tables (14 - 20)
-- Uses NUMERIC(12,2) for all monetary amounts and row-level locking (FOR UPDATE) in triggers.

-- 14. rent_invoices
CREATE TABLE rent_invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    allocation_id UUID NOT NULL,
    invoice_number VARCHAR(50) NOT NULL,
    billing_period_start DATE NOT NULL,
    billing_period_end DATE NOT NULL,
    due_date DATE NOT NULL,
    amount_due NUMERIC(12, 2) NOT NULL,
    amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    balance_due NUMERIC(12, 2) GENERATED ALWAYS AS (amount_due - amount_paid) STORED,
    status VARCHAR(20) NOT NULL DEFAULT 'ISSUED',
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_rent_invoices_period CHECK (billing_period_end > billing_period_start),
    CONSTRAINT ck_rent_invoices_amount_due CHECK (amount_due > 0),
    CONSTRAINT ck_rent_invoices_amount_paid CHECK (amount_paid >= 0 AND amount_paid <= amount_due),
    CONSTRAINT ck_rent_invoices_status
        CHECK (status IN ('DRAFT', 'ISSUED', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', 'VOID')),
    CONSTRAINT uq_rent_invoices_owner_number UNIQUE (owner_id, invoice_number),
    CONSTRAINT uq_rent_invoices_id_owner_tenant UNIQUE (id, owner_id, tenant_id),
    CONSTRAINT fk_rent_invoices_allocation
        FOREIGN KEY (allocation_id, owner_id, property_id, tenant_id)
        REFERENCES bed_allocations(id, owner_id, property_id, tenant_id)
        ON DELETE RESTRICT
);

-- Prevent duplicate non-void invoices for the same allocation and billing period.
CREATE UNIQUE INDEX uq_rent_invoices_allocation_period
    ON rent_invoices (allocation_id, billing_period_start, billing_period_end)
    WHERE status <> 'VOID';

CREATE INDEX ix_rent_invoices_owner_tenant_status ON rent_invoices (owner_id, tenant_id, status);
CREATE INDEX ix_rent_invoices_due_date ON rent_invoices (due_date);

CREATE TRIGGER trg_rent_invoices_updated_at
    BEFORE UPDATE ON rent_invoices
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 15. rent_payments
CREATE TABLE rent_payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    payment_reference VARCHAR(100) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    allocated_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    refunded_amount NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    payment_method VARCHAR(30) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED',
    paid_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    voided_at TIMESTAMPTZ,
    voided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    void_reason TEXT,
    recorded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_rent_payments_amount CHECK (amount > 0),
    CONSTRAINT ck_rent_payments_allocated CHECK (allocated_amount >= 0 AND allocated_amount <= amount),
    CONSTRAINT ck_rent_payments_refunded CHECK (refunded_amount >= 0 AND refunded_amount <= amount),
    CONSTRAINT ck_rent_payments_method
        CHECK (payment_method IN ('CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'CHEQUE')),
    CONSTRAINT ck_rent_payments_status
        CHECK (status IN ('PENDING', 'COMPLETED', 'VOIDED', 'REFUNDED', 'PARTIALLY_REFUNDED')),
    CONSTRAINT uq_rent_payments_owner_reference UNIQUE (owner_id, payment_reference),
    CONSTRAINT uq_rent_payments_id_owner_tenant UNIQUE (id, owner_id, tenant_id),
    CONSTRAINT fk_rent_payments_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_rent_payments_tenant
        FOREIGN KEY (tenant_id, owner_id)
        REFERENCES tenants(id, owner_id)
        ON DELETE RESTRICT
);

CREATE INDEX ix_rent_payments_owner_tenant_status ON rent_payments (owner_id, tenant_id, status);

-- Completed/settled payments must never be physically deleted.
CREATE OR REPLACE FUNCTION fn_prevent_completed_payment_delete()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status IN ('COMPLETED', 'PARTIALLY_REFUNDED', 'REFUNDED') THEN
        RAISE EXCEPTION 'Completed payment % cannot be physically deleted; void or refund instead', OLD.id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN OLD;
END;
$$;

CREATE TRIGGER trg_rent_payments_no_delete_completed
    BEFORE DELETE ON rent_payments
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_completed_payment_delete();

CREATE TRIGGER trg_rent_payments_updated_at
    BEFORE UPDATE ON rent_payments
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 16. payment_allocations
CREATE TABLE payment_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    payment_id UUID NOT NULL,
    invoice_id UUID NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'APPLIED',
    reversed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_payment_allocations_amount CHECK (amount > 0),
    CONSTRAINT ck_payment_allocations_status CHECK (status IN ('APPLIED', 'REVERSED')),
    CONSTRAINT fk_payment_allocations_payment
        FOREIGN KEY (payment_id, owner_id, tenant_id)
        REFERENCES rent_payments(id, owner_id, tenant_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_payment_allocations_invoice
        FOREIGN KEY (invoice_id, owner_id, tenant_id)
        REFERENCES rent_invoices(id, owner_id, tenant_id)
        ON DELETE RESTRICT
);

CREATE UNIQUE INDEX uq_payment_allocations_active_pair
    ON payment_allocations (payment_id, invoice_id)
    WHERE status = 'APPLIED';

CREATE INDEX ix_payment_allocations_invoice_id ON payment_allocations (invoice_id);

-- Transactionally enforce allocation limits and sync invoice/payment totals using FOR UPDATE locks.
CREATE OR REPLACE FUNCTION fn_sync_payment_allocation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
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
                NEW.payment_id, v_payment.status
                USING ERRCODE = 'check_violation';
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

        UPDATE rent_payments
        SET allocated_amount = allocated_amount + NEW.amount
        WHERE id = NEW.payment_id;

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

            UPDATE rent_payments
            SET allocated_amount = GREATEST(0.00, allocated_amount - OLD.amount)
            WHERE id = OLD.payment_id;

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

CREATE TRIGGER trg_payment_allocations_sync
    BEFORE INSERT OR UPDATE OR DELETE ON payment_allocations
    FOR EACH ROW
    EXECUTE FUNCTION fn_sync_payment_allocation();

-- When a payment is voided, automatically reverse all of its APPLIED allocations transactionally.
CREATE OR REPLACE FUNCTION fn_void_payment_reverse_allocations()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status <> 'VOIDED' AND NEW.status = 'VOIDED' THEN
        UPDATE payment_allocations
        SET status = 'REVERSED',
            reversed_at = now()
        WHERE payment_id = NEW.id
          AND status = 'APPLIED';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_rent_payments_void_reverse_allocations
    AFTER UPDATE OF status ON rent_payments
    FOR EACH ROW
    EXECUTE FUNCTION fn_void_payment_reverse_allocations();

-- 17. payment_refunds
CREATE TABLE payment_refunds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    payment_id UUID NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    reason TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED',
    refunded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    refunded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_payment_refunds_amount CHECK (amount > 0),
    CONSTRAINT ck_payment_refunds_status CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED', 'CANCELLED')),
    CONSTRAINT fk_payment_refunds_payment
        FOREIGN KEY (payment_id, owner_id, tenant_id)
        REFERENCES rent_payments(id, owner_id, tenant_id)
        ON DELETE RESTRICT
);

CREATE INDEX ix_payment_refunds_payment_id ON payment_refunds (payment_id);

-- Refunds cannot exceed the remaining refundable amount on the payment.
CREATE OR REPLACE FUNCTION fn_validate_payment_refund()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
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
        status = CASE
            WHEN (refunded_amount + NEW.amount) = amount THEN 'REFUNDED'
            ELSE 'PARTIALLY_REFUNDED'
        END
    WHERE id = NEW.payment_id;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_payment_refunds_validate
    BEFORE INSERT ON payment_refunds
    FOR EACH ROW
    EXECUTE FUNCTION fn_validate_payment_refund();

-- 18. deposits
CREATE TABLE deposits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    allocation_id UUID NOT NULL UNIQUE,
    agreed_amount NUMERIC(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_deposits_agreed_amount CHECK (agreed_amount >= 0),
    CONSTRAINT ck_deposits_status
        CHECK (status IN ('PENDING', 'HELD', 'PARTIALLY_REFUNDED', 'SETTLED', 'FORFEITED')),
    CONSTRAINT uq_deposits_id_owner_tenant UNIQUE (id, owner_id, tenant_id),
    CONSTRAINT fk_deposits_allocation
        FOREIGN KEY (allocation_id, owner_id, property_id, tenant_id)
        REFERENCES bed_allocations(id, owner_id, property_id, tenant_id)
        ON DELETE RESTRICT
);

CREATE INDEX ix_deposits_owner_tenant ON deposits (owner_id, tenant_id);

CREATE TRIGGER trg_deposits_updated_at
    BEFORE UPDATE ON deposits
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();

-- 19. deposit_transactions
CREATE TABLE deposit_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    deposit_id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    txn_type VARCHAR(20) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    reference_number VARCHAR(100),
    notes TEXT,
    recorded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_deposit_transactions_type
        CHECK (txn_type IN ('COLLECTION', 'DEDUCTION', 'REFUND', 'ADJUSTMENT')),
    CONSTRAINT ck_deposit_transactions_amount
        CHECK (amount <> 0 AND (txn_type = 'ADJUSTMENT' OR amount > 0)),
    CONSTRAINT fk_deposit_transactions_deposit
        FOREIGN KEY (deposit_id, owner_id, tenant_id)
        REFERENCES deposits(id, owner_id, tenant_id)
        ON DELETE RESTRICT
);

CREATE INDEX ix_deposit_transactions_deposit_id ON deposit_transactions (deposit_id, occurred_at);

-- Compute deposit balance dynamically from the transaction ledger.
CREATE OR REPLACE FUNCTION fn_get_deposit_balance(p_deposit_id UUID)
RETURNS NUMERIC(12, 2)
LANGUAGE sql
STABLE
AS $$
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

-- Enforce that refunds/deductions never exceed available ledger balance and keep ledger immutable.
CREATE OR REPLACE FUNCTION fn_validate_deposit_transaction()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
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
    v_delta := CASE
        WHEN NEW.txn_type IN ('COLLECTION', 'ADJUSTMENT') THEN NEW.amount
        ELSE -NEW.amount
    END;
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

CREATE TRIGGER trg_deposit_transactions_validate
    BEFORE INSERT OR UPDATE OR DELETE ON deposit_transactions
    FOR EACH ROW
    EXECUTE FUNCTION fn_validate_deposit_transaction();

-- 20. expenses
CREATE TABLE expenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL,
    property_id UUID NOT NULL,
    category VARCHAR(50) NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    expense_date DATE NOT NULL,
    vendor_name VARCHAR(150),
    description TEXT,
    receipt_url TEXT,
    recorded_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_expenses_category
        CHECK (category IN ('ELECTRICITY', 'WATER', 'INTERNET', 'MAINTENANCE', 'STAFF_SALARY', 'HOUSEKEEPING', 'TAX', 'OTHER')),
    CONSTRAINT ck_expenses_amount CHECK (amount > 0),
    CONSTRAINT fk_expenses_property
        FOREIGN KEY (property_id, owner_id)
        REFERENCES pg_properties(id, owner_id)
        ON DELETE RESTRICT
);

CREATE INDEX ix_expenses_owner_property_date ON expenses (owner_id, property_id, expense_date);

CREATE TRIGGER trg_expenses_updated_at
    BEFORE UPDATE ON expenses
    FOR EACH ROW
    EXECUTE FUNCTION fn_set_updated_at();
