import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

export default function OwnerExpensesPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [properties, setProperties] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    property_id: "",
    category: "ELECTRICITY",
    amount: "",
    expense_date: new Date().toISOString().slice(0, 10),
    vendor_name: "",
    description: "",
  });
  const [receiptFile, setReceiptFile] = useState(null);
  const [voidModal, setVoidModal] = useState({ show: false, expense: null, reason: "" });

  const loadExpenses = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [expRes, propRes] = await Promise.all([
        apiClient.get("/expenses", { params: { page, page_size: 10 } }),
        apiClient.get("/properties", { params: { page: 1, page_size: 100 } }),
      ]);
      const env = unwrapEnvelope(expRes);
      setRows(env.data || []);
      setMeta(env.meta || null);
      const pList = unwrapData(propRes) || [];
      setProperties(pList);
      if (pList.length > 0 && !form.property_id) {
        setForm((f) => ({ ...f, property_id: pList[0].id }));
      }
    } catch (err) {
      setError(extractApiError(err, "Failed to load expenses").message);
    } finally {
      setLoading(false);
    }
  }, [page, form.property_id]);

  useEffect(() => {
    loadExpenses();
  }, [loadExpenses]);

  async function handleCreateExpense(e) {
    e.preventDefault();
    if (!form.property_id) return;
    setSubmitting(true);
    try {
      const res = await apiClient.post("/expenses", {
        property_id: form.property_id,
        category: form.category,
        amount: form.amount,
        expense_date: form.expense_date,
        vendor_name: form.vendor_name.trim() || null,
        description: form.description.trim() || null,
      });
      const created = unwrapData(res);
      if (receiptFile && created?.id) {
        const fd = new FormData();
        fd.append("file", receiptFile);
        await apiClient.post(`/expenses/${created.id}/receipt`, fd, {
          headers: { "Content-Type": "multipart/form-data" },
        });
      }
      showSuccess("Expense recorded");
      setForm((f) => ({ ...f, amount: "", vendor_name: "", description: "" }));
      setReceiptFile(null);
      await loadExpenses();
    } catch (err) {
      showError(extractApiError(err, "Failed to save expense").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmVoid() {
    if (!voidModal.expense) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/expenses/${voidModal.expense.id}/void`, {
        reason: voidModal.reason.trim(),
      });
      showSuccess("Expense voided");
      setVoidModal({ show: false, expense: null, reason: "" });
      await loadExpenses();
    } catch (err) {
      showError(extractApiError(err, "Failed to void expense").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownloadReceipt(expense) {
    try {
      const res = await apiClient.get(`/expenses/${expense.id}/receipt`, {
        responseType: "blob",
      });
      const blob = new Blob([res.data]);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `expense-receipt-${expense.id}`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showError(extractApiError(err, "Failed to download receipt").message);
    }
  }

  const propMap = Object.fromEntries(properties.map((p) => [p.id, p.name]));

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Expenses</h1>

      <div className="card pgc-stat-card mb-4">
        <div className="card-header bg-white fw-semibold small">Add Property Expense</div>
        <div className="card-body">
          <form onSubmit={handleCreateExpense} className="row g-2 align-items-end">
            <div className="col-md-3">
              <FormField
                name="exp_prop"
                label="Property"
                type="select"
                required
                className="mb-0"
                value={form.property_id}
                options={properties.map((p) => ({ value: p.id, label: p.name }))}
                onChange={(e) => setForm((f) => ({ ...f, property_id: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="exp_cat"
                label="Category"
                type="select"
                className="mb-0"
                value={form.category}
                options={[
                  { value: "ELECTRICITY", label: "Electricity" },
                  { value: "WATER", label: "Water" },
                  { value: "MAINTENANCE", label: "Maintenance" },
                  { value: "SALARY", label: "Salary" },
                  { value: "FOOD", label: "Food" },
                  { value: "OTHER", label: "Other" },
                ]}
                onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="exp_amt"
                label="Amount"
                type="number"
                step="0.01"
                required
                className="mb-0"
                value={form.amount}
                onChange={(e) => setForm((f) => ({ ...f, amount: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="exp_date"
                label="Date"
                type="date"
                required
                className="mb-0"
                value={form.expense_date}
                onChange={(e) => setForm((f) => ({ ...f, expense_date: e.target.value }))}
              />
            </div>
            <div className="col-md-3">
              <FormField
                name="exp_vendor"
                label="Vendor"
                className="mb-0"
                value={form.vendor_name}
                onChange={(e) => setForm((f) => ({ ...f, vendor_name: e.target.value }))}
              />
            </div>
            <div className="col-md-6">
              <FormField
                name="exp_desc"
                label="Notes"
                className="mb-0"
                value={form.description}
                onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              />
            </div>
            <div className="col-md-4">
              <label htmlFor="exp-receipt" className="form-label small fw-medium mb-1">
                Receipt (optional JPG/PNG/PDF)
              </label>
              <input
                id="exp-receipt"
                type="file"
                accept="image/jpeg,image/png,image/webp,application/pdf"
                className="form-control form-control-sm"
                onChange={(e) => setReceiptFile(e.target.files?.[0] || null)}
              />
            </div>
            <div className="col-md-2">
              <button
                type="submit"
                className="btn btn-primary btn-sm w-100"
                disabled={submitting || !form.property_id}
              >
                Add Expense
              </button>
            </div>
          </form>
        </div>
      </div>

      {error ? <div className="alert alert-danger">{error}</div> : null}

      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        columns={[
          { key: "expense_date", label: "Date", render: (r) => formatDate(r.expense_date) },
          {
            key: "property_id",
            label: "Property",
            render: (r) => propMap[r.property_id] || r.property_id,
          },
          { key: "category", label: "Category" },
          { key: "vendor_name", label: "Vendor", render: (r) => r.vendor_name || "-" },
          { key: "amount", label: "Amount", render: (r) => formatINR(r.amount) },
          {
            key: "status",
            label: "Status",
            render: (r) => <StatusBadge status={r.is_voided ? "VOIDED" : "ACTIVE"} />,
          },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex gap-1">
                {r.receipt_url ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-primary"
                    onClick={() => handleDownloadReceipt(r)}
                  >
                    Receipt
                  </button>
                ) : null}
                {!r.is_voided ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    onClick={() => setVoidModal({ show: true, expense: r, reason: "" })}
                  >
                    Void
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      <ConfirmModal
        show={voidModal.show}
        title="Void Expense"
        message={`Soft-void this ${formatINR(voidModal.expense?.amount)} expense?`}
        confirmLabel="Void Expense"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={handleConfirmVoid}
        onCancel={() => setVoidModal({ show: false, expense: null, reason: "" })}
      >
        <FormField
          name="void_reason"
          label="Void Reason"
          required
          value={voidModal.reason}
          onChange={(e) => setVoidModal((s) => ({ ...s, reason: e.target.value }))}
        />
      </ConfirmModal>
    </div>
  );
}
