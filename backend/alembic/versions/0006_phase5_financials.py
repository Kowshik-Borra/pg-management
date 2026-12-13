"""Phase 5 schema updates: billing_month, PENDING/PARTIAL/CANCELLED statuses, receipt counter, rent adjustments, expense soft-void.

Revision ID: 0006_phase5_financials
Revises: 0005_phase4_prop_tenant_book
Create Date: 2026-12-09 15:40:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_phase5_financials"
down_revision: Union[str, Sequence[str], None] = "0005_phase4_prop_tenant_book"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. rent_invoices: add billing_month (auto-derived from billing_period_start) + PENDING/PARTIAL/CANCELLED statuses
    op.add_column("rent_invoices", sa.Column("billing_month", sa.Date(), nullable=True))
    op.execute("UPDATE rent_invoices SET billing_month = date_trunc('month', billing_period_start)::date;")
    op.alter_column("rent_invoices", "billing_month", existing_type=sa.Date(), nullable=False)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_set_invoice_billing_month()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.billing_month IS NULL THEN
                NEW.billing_month := date_trunc('month', NEW.billing_period_start)::date;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        "CREATE TRIGGER trg_rent_invoices_billing_month BEFORE INSERT OR UPDATE ON rent_invoices "
        "FOR EACH ROW EXECUTE FUNCTION fn_set_invoice_billing_month();"
    )

    op.drop_constraint("ck_rent_invoices_rent_invoices_status", "rent_invoices", type_="check")
    op.create_check_constraint(
        "ck_rent_invoices_rent_invoices_status",
        "rent_invoices",
        "status IN ('DRAFT', 'ISSUED', 'PENDING', 'PARTIALLY_PAID', 'PARTIAL', 'PAID', 'OVERDUE', 'VOID', 'CANCELLED')",
    )
    op.create_index(
        "uq_rent_invoices_allocation_month",
        "rent_invoices",
        ["allocation_id", "billing_month"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('VOID', 'CANCELLED')"),
    )

    # Update payment allocation sync trigger so PENDING->PARTIAL->PAID and ISSUED->PARTIALLY_PAID->PAID both work.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_sync_payment_allocation()
        RETURNS TRIGGER LANGUAGE plpgsql AS $$
        DECLARE
            v_payment rent_payments%ROWTYPE;
            v_invoice rent_invoices%ROWTYPE;
            v_new_paid NUMERIC(12, 2);
            v_is_phase5 BOOLEAN;
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'APPLIED' THEN
                    RETURN NEW;
                END IF;
                SELECT * INTO v_payment FROM rent_payments WHERE id = NEW.payment_id FOR UPDATE;
                SELECT * INTO v_invoice FROM rent_invoices WHERE id = NEW.invoice_id FOR UPDATE;
                IF v_payment.status NOT IN ('COMPLETED', 'PARTIALLY_REFUNDED') THEN
                    RAISE EXCEPTION 'Only COMPLETED payments can be allocated (payment % is %)',
                        NEW.payment_id, v_payment.status USING ERRCODE = 'check_violation';
                END IF;
                IF v_invoice.status IN ('VOID', 'CANCELLED') THEN
                    RAISE EXCEPTION 'Cannot allocate payment to % invoice %', v_invoice.status, NEW.invoice_id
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

                v_is_phase5 := v_invoice.status IN ('PENDING', 'PARTIAL', 'OVERDUE');
                v_new_paid := v_invoice.amount_paid + NEW.amount;
                UPDATE rent_payments SET allocated_amount = allocated_amount + NEW.amount WHERE id = NEW.payment_id;
                UPDATE rent_invoices
                SET amount_paid = v_new_paid,
                    status = CASE
                        WHEN v_new_paid = amount_due THEN 'PAID'
                        WHEN v_new_paid > 0 THEN CASE WHEN v_is_phase5 THEN 'PARTIAL' ELSE 'PARTIALLY_PAID' END
                        ELSE CASE WHEN v_is_phase5 THEN 'PENDING' ELSE 'ISSUED' END
                    END
                WHERE id = NEW.invoice_id;
                RETURN NEW;

            ELSIF TG_OP = 'UPDATE' THEN
                IF OLD.status = 'APPLIED' AND NEW.status = 'REVERSED' THEN
                    SELECT * INTO v_payment FROM rent_payments WHERE id = OLD.payment_id FOR UPDATE;
                    SELECT * INTO v_invoice FROM rent_invoices WHERE id = OLD.invoice_id FOR UPDATE;
                    v_is_phase5 := v_invoice.status IN ('PENDING', 'PARTIAL', 'OVERDUE');
                    v_new_paid := GREATEST(0.00, v_invoice.amount_paid - OLD.amount);
                    UPDATE rent_payments SET allocated_amount = GREATEST(0.00, allocated_amount - OLD.amount) WHERE id = OLD.payment_id;
                    UPDATE rent_invoices
                    SET amount_paid = v_new_paid,
                        status = CASE
                            WHEN status IN ('VOID', 'CANCELLED') THEN status
                            WHEN v_new_paid = 0 THEN CASE WHEN v_is_phase5 THEN 'PENDING' ELSE 'ISSUED' END
                            WHEN v_new_paid < amount_due THEN CASE WHEN v_is_phase5 THEN 'PARTIAL' ELSE 'PARTIALLY_PAID' END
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
        """
    )

    # 2. rent_payments: allow OTHER payment_method + per-owner sequential receipt_number
    op.drop_constraint("ck_rent_payments_rent_payments_method", "rent_payments", type_="check")
    op.create_check_constraint(
        "ck_rent_payments_rent_payments_method",
        "rent_payments",
        "payment_method IN ('CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'CHEQUE', 'OTHER')",
    )
    op.add_column("rent_payments", sa.Column("receipt_number", sa.String(length=50), nullable=True))
    op.create_unique_constraint("uq_rent_payments_owner_receipt", "rent_payments", ["owner_id", "receipt_number"])

    op.create_table(
        "owner_receipt_counters",
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_number", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["owner_profiles.id"], name="fk_owner_receipt_counters_owner", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_id", name="pk_owner_receipt_counters"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON owner_receipt_counters TO pgconnect_app;")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fn_next_receipt_number(p_owner_id UUID)
        RETURNS VARCHAR(50)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            v_next BIGINT;
        BEGIN
            INSERT INTO owner_receipt_counters (owner_id, last_number)
            VALUES (p_owner_id, 1)
            ON CONFLICT (owner_id) DO UPDATE
                SET last_number = owner_receipt_counters.last_number + 1
            RETURNING last_number INTO v_next;

            RETURN 'RCP-' || lpad(v_next::text, 6, '0');
        END;
        $$;
        """
    )
    op.execute("GRANT EXECUTE ON FUNCTION fn_next_receipt_number(UUID) TO pgconnect_app;")

    # 3. rent_adjustments: immutable ledger for invoice discounts and extra charges
    op.create_table(
        "rent_adjustments",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("adjustment_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("adjustment_type IN ('DISCOUNT', 'EXTRA_CHARGE')", name="ck_rent_adjustments_type"),
        sa.CheckConstraint("amount > 0", name="ck_rent_adjustments_amount"),
        sa.ForeignKeyConstraint(
            ["invoice_id", "owner_id", "tenant_id"],
            ["rent_invoices.id", "rent_invoices.owner_id", "rent_invoices.tenant_id"],
            name="fk_rent_adjustments_invoice",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"], name="fk_rent_adjustments_recorded_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_rent_adjustments"),
    )
    op.create_index("ix_rent_adjustments_invoice_id", "rent_adjustments", ["invoice_id"], unique=False)
    op.execute("GRANT SELECT, INSERT ON rent_adjustments TO pgconnect_app;")
    op.execute("ALTER TABLE rent_adjustments ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE rent_adjustments FORCE ROW LEVEL SECURITY;")
    op.execute("CREATE POLICY p_rent_adjustments_super_admin ON rent_adjustments FOR ALL USING (app_is_super_admin()) WITH CHECK (app_is_super_admin());")
    op.execute(
        "CREATE POLICY p_rent_adjustments_owner ON rent_adjustments FOR ALL "
        "USING (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id()) "
        "WITH CHECK (app_current_role() = 'PG_OWNER' AND owner_id = app_current_owner_id());"
    )
    op.execute(
        "CREATE POLICY p_rent_adjustments_tenant_read ON rent_adjustments FOR SELECT "
        "USING (app_current_role() = 'TENANT' AND tenant_id = app_current_tenant_id());"
    )

    # 4. expenses: support SALARY / FOOD categories and soft-void fields
    op.drop_constraint("ck_expenses_expenses_category", "expenses", type_="check")
    op.create_check_constraint(
        "ck_expenses_expenses_category",
        "expenses",
        "category IN ('ELECTRICITY', 'WATER', 'INTERNET', 'MAINTENANCE', 'SALARY', 'STAFF_SALARY', 'FOOD', 'HOUSEKEEPING', 'TAX', 'OTHER')",
    )
    op.add_column("expenses", sa.Column("is_voided", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("expenses", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("expenses", sa.Column("voided_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("expenses", sa.Column("void_reason", sa.Text(), nullable=True))
    op.create_foreign_key("fk_expenses_voided_by_users", "expenses", "users", ["voided_by"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_expenses_voided_by_users", "expenses", type_="foreignkey")
    op.drop_column("expenses", "void_reason")
    op.drop_column("expenses", "voided_by")
    op.drop_column("expenses", "voided_at")
    op.drop_column("expenses", "is_voided")
    op.drop_constraint("ck_expenses_expenses_category", "expenses", type_="check")
    op.create_check_constraint(
        "ck_expenses_expenses_category",
        "expenses",
        "category IN ('ELECTRICITY', 'WATER', 'INTERNET', 'MAINTENANCE', 'STAFF_SALARY', 'HOUSEKEEPING', 'TAX', 'OTHER')",
    )

    op.drop_table("rent_adjustments")
    op.execute("DROP FUNCTION IF EXISTS fn_next_receipt_number(UUID);")
    op.drop_table("owner_receipt_counters")

    op.drop_constraint("uq_rent_payments_owner_receipt", "rent_payments", type_="unique")
    op.drop_column("rent_payments", "receipt_number")
    op.drop_constraint("ck_rent_payments_rent_payments_method", "rent_payments", type_="check")
    op.create_check_constraint(
        "ck_rent_payments_rent_payments_method",
        "rent_payments",
        "payment_method IN ('CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'CHEQUE')",
    )

    op.drop_index("uq_rent_invoices_allocation_month", table_name="rent_invoices")
    op.execute("DROP TRIGGER IF EXISTS trg_rent_invoices_billing_month ON rent_invoices;")
    op.execute("DROP FUNCTION IF EXISTS fn_set_invoice_billing_month();")
    op.drop_constraint("ck_rent_invoices_rent_invoices_status", "rent_invoices", type_="check")
    op.create_check_constraint(
        "ck_rent_invoices_rent_invoices_status",
        "rent_invoices",
        "status IN ('DRAFT', 'ISSUED', 'PARTIALLY_PAID', 'PAID', 'OVERDUE', 'VOID')",
    )
    op.drop_column("rent_invoices", "billing_month")
