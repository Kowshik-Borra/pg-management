import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatDateTime, formatINR } from "../../utils/formatters";

export default function OwnerRentPage() {
  const { showSuccess, showError } = useToast();
  const [tab, setTab] = useState("invoices");

  const [invoices, setInvoices] = useState([]);
  const [invMeta, setInvMeta] = useState(null);
  const [invPage, setInvPage] = useState(1);

  const [payments, setPayments] = useState([]);
  const [payMeta, setPayMeta] = useState(null);
  const [payPage, setPayPage] = useState(1);

  const [overdue, setOverdue] = useState([]);
  const [allocations, setAllocations] = useState([]);
  const [tenantsMap, setTenantsMap] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [genMonth, setGenMonth] = useState(new Date().toISOString().slice(0, 7));
  const [dueDay, setDueDay] = useState("5");
  const [submitting, setSubmitting] = useState(false);

  const [payModal, setPayModal] = useState({ show: false, invoice: null });
  const [payForm, setPayForm] = useState({
    amount: "",
    payment_method: "UPI",
    payment_reference: "",
  });
  const [payError, setPayError] = useState("");

  const [adjustModal, setAdjustModal] = useState({ show: false, invoice: null });
  const [adjustForm, setAdjustForm] = useState({
    adjustment_type: "DISCOUNT",
    amount: "",
    reason: "",
  });

  const [refundModal, setRefundModal] = useState({ show: false, payment: null, amount: "", reason: "" });

  const [manualForm, setManualForm] = useState({
    allocation_id: "",
    billing_month: new Date().toISOString().slice(0, 7),
    notes: "",
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [invRes, payRes, ovRes, alRes, tRes] = await Promise.all([
        apiClient.get("/rent/invoices", { params: { page: invPage, page_size: 10 } }),
        apiClient.get("/rent/payments", { params: { page: payPage, page_size: 10 } }),
        apiClient.get("/rent/overdue"),
        apiClient.get("/allocations", { params: { page: 1, page_size: 100 } }),
        apiClient.get("/tenants", { params: { page: 1, page_size: 100 } }),
      ]);
      const invEnv = unwrapEnvelope(invRes);
      const payEnv = unwrapEnvelope(payRes);
      setInvoices(invEnv.data || []);
      setInvMeta(invEnv.meta || null);
      setPayments(payEnv.data || []);
      setPayMeta(payEnv.meta || null);
      setOverdue(unwrapData(ovRes) || []);
      const alList = unwrapData(alRes) || [];
      setAllocations(alList);
      if (alList.length > 0 && !manualForm.allocation_id) {
        setManualForm((f) => ({ ...f, allocation_id: alList[0].id }));
      }
      setTenantsMap(Object.fromEntries((unwrapData(tRes) || []).map((t) => [t.id, t.full_name])));
    } catch (err) {
      setError(extractApiError(err, "Failed to load rent records").message);
    } finally {
      setLoading(false);
    }
  }, [invPage, payPage, manualForm.allocation_id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleBulkGenerate(e) {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await apiClient.post("/rent/invoices/generate", {
        billing_month: `${genMonth}-01`,
        due_day: Number(dueDay) || 5,
      });
      const out = unwrapData(res);
      showSuccess(
        `Generated ${out?.generated_count ?? 0} invoice(s), skipped ${out?.skipped_count ?? 0}`
      );
      await loadAll();
    } catch (err) {
      showError(extractApiError(err, "Bulk generation failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleManualInvoice(e) {
    e.preventDefault();
    if (!manualForm.allocation_id) return;
    setSubmitting(true);
    try {
      await apiClient.post("/rent/invoices", {
        allocation_id: manualForm.allocation_id,
        billing_month: `${manualForm.billing_month}-01`,
        notes: manualForm.notes.trim() || null,
      });
      showSuccess("Manual invoice generated");
      setManualForm((f) => ({ ...f, notes: "" }));
      await loadAll();
    } catch (err) {
      showError(extractApiError(err, "Failed to generate invoice").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleMarkOverdue() {
    try {
      const res = await apiClient.post("/rent/overdue/mark", {});
      const out = unwrapData(res);
      showSuccess(`Marked ${out?.updated_count ?? 0} invoice(s) as OVERDUE`);
      await loadAll();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  function openRecordPayment(inv) {
    setPayModal({ show: true, invoice: inv });
    setPayForm({
      amount: String(inv.balance_due ?? ""),
      payment_method: "UPI",
      payment_reference: "",
    });
    setPayError("");
  }

  async function handleRecordPayment(e) {
    e.preventDefault();
    if (!payModal.invoice) return;
    setPayError("");
    setSubmitting(true);
    try {
      await apiClient.post("/rent/payments", {
        invoice_id: payModal.invoice.id,
        amount: payForm.amount,
        payment_method: payForm.payment_method,
        payment_reference: payForm.payment_reference.trim() || null,
      });
      showSuccess("Payment recorded");
      setPayModal({ show: false, invoice: null });
      await loadAll();
    } catch (err) {
      setPayError(extractApiError(err, "Payment failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAdjustmentSubmit(e) {
    e.preventDefault();
    if (!adjustModal.invoice) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/rent/invoices/${adjustModal.invoice.id}/adjustments`, {
        adjustment_type: adjustForm.adjustment_type,
        amount: adjustForm.amount,
        reason: adjustForm.reason.trim(),
      });
      showSuccess("Adjustment applied");
      setAdjustModal({ show: false, invoice: null });
      setAdjustForm({ adjustment_type: "DISCOUNT", amount: "", reason: "" });
      await loadAll();
    } catch (err) {
      showError(extractApiError(err, "Failed to apply adjustment").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmRefund() {
    if (!refundModal.payment) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/rent/payments/${refundModal.payment.id}/refunds`, {
        amount: refundModal.amount,
        reason: refundModal.reason.trim(),
      });
      showSuccess("Refund recorded and invoice reconciled");
      setRefundModal({ show: false, payment: null, amount: "", reason: "" });
      await loadAll();
    } catch (err) {
      showError(extractApiError(err, "Refund failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownloadReceipt(payment) {
    try {
      const res = await apiClient.get(`/rent/payments/${payment.id}/receipt`, {
        responseType: "blob",
      });
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${payment.receipt_number || "receipt"}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showError(extractApiError(err, "Failed to download receipt").message);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Rent Invoices & Payments</h1>
        <button
          type="button"
          className="btn btn-outline-warning btn-sm"
          onClick={handleMarkOverdue}
        >
          Refresh Overdue Statuses
        </button>
      </div>

      {/* Bulk & manual generators */}
      <div className="row g-3 mb-4">
        <div className="col-md-6">
          <div className="card pgc-stat-card h-100">
            <div className="card-header bg-white fw-semibold small">
              Monthly Bulk Invoice Generator
            </div>
            <div className="card-body">
              <form onSubmit={handleBulkGenerate} className="row g-2 align-items-end">
                <div className="col-5">
                  <FormField
                    name="gen_month"
                    label="Billing Month"
                    type="month"
                    required
                    className="mb-0"
                    value={genMonth}
                    onChange={(e) => setGenMonth(e.target.value)}
                  />
                </div>
                <div className="col-3">
                  <FormField
                    name="due_day"
                    label="Due Day"
                    type="number"
                    min="1"
                    max="28"
                    className="mb-0"
                    value={dueDay}
                    onChange={(e) => setDueDay(e.target.value)}
                  />
                </div>
                <div className="col-4">
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm w-100"
                    disabled={submitting}
                  >
                    Generate All
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>

        <div className="col-md-6">
          <div className="card pgc-stat-card h-100">
            <div className="card-header bg-white fw-semibold small">Manual Invoice</div>
            <div className="card-body">
              <form onSubmit={handleManualInvoice} className="row g-2 align-items-end">
                <div className="col-5">
                  <FormField
                    name="manual_alloc"
                    label="Allocation"
                    type="select"
                    required
                    className="mb-0"
                    value={manualForm.allocation_id}
                    options={allocations.map((a) => ({
                      value: a.id,
                      label: `${tenantsMap[a.tenant_id] || "Tenant"} (${a.status})`,
                    }))}
                    onChange={(e) =>
                      setManualForm((f) => ({ ...f, allocation_id: e.target.value }))
                    }
                  />
                </div>
                <div className="col-4">
                  <FormField
                    name="manual_month"
                    label="Month"
                    type="month"
                    required
                    className="mb-0"
                    value={manualForm.billing_month}
                    onChange={(e) =>
                      setManualForm((f) => ({ ...f, billing_month: e.target.value }))
                    }
                  />
                </div>
                <div className="col-3">
                  <button
                    type="submit"
                    className="btn btn-outline-primary btn-sm w-100"
                    disabled={submitting || !manualForm.allocation_id}
                  >
                    Create
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      </div>

      {/* Record Payment Inline Panel */}
      {payModal.show && payModal.invoice ? (
        <div className="card pgc-stat-card border-primary mb-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>Record Payment for {payModal.invoice.invoice_number}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close payment form"
              onClick={() => setPayModal({ show: false, invoice: null })}
            />
          </div>
          <div className="card-body">
            <p className="small text-muted mb-2">
              Outstanding Balance: <strong>{formatINR(payModal.invoice.balance_due)}</strong>
            </p>
            {payError ? (
              <div className="alert alert-danger py-2 small" role="alert">
                {payError}
              </div>
            ) : null}
            <form onSubmit={handleRecordPayment} className="row g-2 align-items-end">
              <div className="col-md-3">
                <FormField
                  name="pay_amount"
                  label="Payment Amount"
                  type="number"
                  step="0.01"
                  required
                  className="mb-0"
                  value={payForm.amount}
                  onChange={(e) => setPayForm((f) => ({ ...f, amount: e.target.value }))}
                />
              </div>
              <div className="col-md-3">
                <FormField
                  name="pay_method"
                  label="Method"
                  type="select"
                  className="mb-0"
                  value={payForm.payment_method}
                  options={[
                    { value: "UPI", label: "UPI" },
                    { value: "CASH", label: "Cash" },
                    { value: "BANK_TRANSFER", label: "Bank Transfer" },
                    { value: "CARD", label: "Card" },
                    { value: "OTHER", label: "Other" },
                  ]}
                  onChange={(e) => setPayForm((f) => ({ ...f, payment_method: e.target.value }))}
                />
              </div>
              <div className="col-md-3">
                <FormField
                  name="pay_ref"
                  label="Reference"
                  className="mb-0"
                  value={payForm.payment_reference}
                  onChange={(e) =>
                    setPayForm((f) => ({ ...f, payment_reference: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-3">
                <button type="submit" className="btn btn-success w-100" disabled={submitting}>
                  {submitting ? "Recording..." : "Submit Payment"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Adjustment Inline Panel */}
      {adjustModal.show && adjustModal.invoice ? (
        <div className="card pgc-stat-card border-info mb-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>Adjust Invoice {adjustModal.invoice.invoice_number}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close adjustment form"
              onClick={() => setAdjustModal({ show: false, invoice: null })}
            />
          </div>
          <div className="card-body">
            <form onSubmit={handleAdjustmentSubmit} className="row g-2 align-items-end">
              <div className="col-md-3">
                <FormField
                  name="adj_type"
                  label="Type"
                  type="select"
                  className="mb-0"
                  value={adjustForm.adjustment_type}
                  options={[
                    { value: "DISCOUNT", label: "Discount (-)" },
                    { value: "EXTRA_CHARGE", label: "Extra Charge (+)" },
                  ]}
                  onChange={(e) =>
                    setAdjustForm((f) => ({ ...f, adjustment_type: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-3">
                <FormField
                  name="adj_amount"
                  label="Amount"
                  type="number"
                  step="0.01"
                  required
                  className="mb-0"
                  value={adjustForm.amount}
                  onChange={(e) => setAdjustForm((f) => ({ ...f, amount: e.target.value }))}
                />
              </div>
              <div className="col-md-4">
                <FormField
                  name="adj_reason"
                  label="Reason"
                  required
                  className="mb-0"
                  value={adjustForm.reason}
                  onChange={(e) => setAdjustForm((f) => ({ ...f, reason: e.target.value }))}
                />
              </div>
              <div className="col-md-2">
                <button type="submit" className="btn btn-info text-white w-100" disabled={submitting}>
                  Apply
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {/* Tabs */}
      <ul className="nav nav-tabs mb-3">
        <li className="nav-item">
          <button
            type="button"
            className={`nav-link ${tab === "invoices" ? "active" : ""}`}
            onClick={() => setTab("invoices")}
          >
            Invoices ({invoices.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            type="button"
            className={`nav-link ${tab === "payments" ? "active" : ""}`}
            onClick={() => setTab("payments")}
          >
            Payments & Receipts ({payments.length})
          </button>
        </li>
        <li className="nav-item">
          <button
            type="button"
            className={`nav-link ${tab === "overdue" ? "active" : ""}`}
            onClick={() => setTab("overdue")}
          >
            Overdue ({overdue.length})
          </button>
        </li>
      </ul>

      {error ? <div className="alert alert-danger">{error}</div> : null}

      {tab === "invoices" ? (
        <DataTable
          loading={loading}
          rows={invoices}
          meta={invMeta}
          onPageChange={setInvPage}
          columns={[
            { key: "invoice_number", label: "Invoice #" },
            {
              key: "tenant_id",
              label: "Tenant",
              render: (r) => tenantsMap[r.tenant_id] || r.tenant_id,
            },
            { key: "billing_month", label: "Month", render: (r) => formatDate(r.billing_month) },
            { key: "amount_due", label: "Billed", render: (r) => formatINR(r.amount_due) },
            { key: "amount_paid", label: "Paid", render: (r) => formatINR(r.amount_paid) },
            { key: "balance_due", label: "Balance", render: (r) => formatINR(r.balance_due) },
            { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
            {
              key: "actions",
              label: "Actions",
              render: (r) => (
                <div className="d-flex gap-1">
                  {Number(r.balance_due) > 0 && r.status !== "CANCELLED" ? (
                    <button
                      type="button"
                      className="btn btn-sm btn-success"
                      onClick={() => openRecordPayment(r)}
                    >
                      Record Payment
                    </button>
                  ) : null}
                  {r.status !== "CANCELLED" ? (
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-secondary"
                      onClick={() => setAdjustModal({ show: true, invoice: r })}
                    >
                      Adjust
                    </button>
                  ) : null}
                </div>
              ),
            },
          ]}
        />
      ) : null}

      {tab === "payments" ? (
        <DataTable
          loading={loading}
          rows={payments}
          meta={payMeta}
          onPageChange={setPayPage}
          columns={[
            {
              key: "receipt_number",
              label: "Receipt #",
              render: (r) => r.receipt_number || r.payment_reference,
            },
            {
              key: "tenant_id",
              label: "Tenant",
              render: (r) => tenantsMap[r.tenant_id] || r.tenant_id,
            },
            { key: "amount", label: "Amount", render: (r) => formatINR(r.amount) },
            { key: "refunded_amount", label: "Refunded", render: (r) => formatINR(r.refunded_amount) },
            { key: "payment_method", label: "Method" },
            { key: "paid_at", label: "Paid At", render: (r) => formatDateTime(r.paid_at) },
            {
              key: "actions",
              label: "Actions",
              render: (r) => (
                <div className="d-flex gap-1">
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-primary"
                    onClick={() => handleDownloadReceipt(r)}
                  >
                    PDF Receipt
                  </button>
                  {Number(r.amount) - Number(r.refunded_amount) > 0 ? (
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger"
                      onClick={() =>
                        setRefundModal({
                          show: true,
                          payment: r,
                          amount: String(Number(r.amount) - Number(r.refunded_amount)),
                          reason: "",
                        })
                      }
                    >
                      Refund
                    </button>
                  ) : null}
                </div>
              ),
            },
          ]}
        />
      ) : null}

      {tab === "overdue" ? (
        <DataTable
          loading={loading}
          rows={overdue}
          emptyTitle="No overdue invoices"
          columns={[
            { key: "invoice_number", label: "Invoice #" },
            {
              key: "tenant_id",
              label: "Tenant",
              render: (r) => tenantsMap[r.tenant_id] || r.tenant_id,
            },
            { key: "due_date", label: "Due Date", render: (r) => formatDate(r.due_date) },
            { key: "balance_due", label: "Balance", render: (r) => formatINR(r.balance_due) },
            { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          ]}
        />
      ) : null}

      <ConfirmModal
        show={refundModal.show}
        title="Refund Payment"
        message={`Issue a refund for receipt ${refundModal.payment?.receipt_number || ""}?`}
        confirmLabel="Confirm Refund"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={handleConfirmRefund}
        onCancel={() => setRefundModal({ show: false, payment: null, amount: "", reason: "" })}
      >
        <FormField
          name="refund_amt"
          label="Refund Amount"
          type="number"
          step="0.01"
          required
          value={refundModal.amount}
          onChange={(e) => setRefundModal((s) => ({ ...s, amount: e.target.value }))}
        />
        <FormField
          name="refund_reason"
          label="Refund Reason"
          required
          value={refundModal.reason}
          onChange={(e) => setRefundModal((s) => ({ ...s, reason: e.target.value }))}
        />
      </ConfirmModal>
    </div>
  );
}
