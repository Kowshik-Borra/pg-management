import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime, formatINR } from "../../utils/formatters";

export default function OwnerDepositsPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [allocations, setAllocations] = useState([]);
  const [tenantsMap, setTenantsMap] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [createForm, setCreateForm] = useState({
    allocation_id: "",
    agreed_amount: "10000",
    collected_amount: "10000",
    reference_number: "",
  });
  const [submitting, setSubmitting] = useState(false);

  const [deductModal, setDeductModal] = useState({ show: false, deposit: null, amount: "", reason: "" });
  const [refundModal, setRefundModal] = useState({
    show: false,
    deposit: null,
    amount: "",
    reason: "",
    override_active_stay: false,
  });
  const [ledgerView, setLedgerView] = useState({ deposit: null, txns: [] });

  const loadDeposits = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [depRes, alRes, tRes] = await Promise.all([
        apiClient.get("/deposits", { params: { page, page_size: 10 } }),
        apiClient.get("/allocations", { params: { page: 1, page_size: 100 } }),
        apiClient.get("/tenants", { params: { page: 1, page_size: 100 } }),
      ]);
      const depEnv = unwrapEnvelope(depRes);
      setRows(depEnv.data || []);
      setMeta(depEnv.meta || null);
      const alList = unwrapData(alRes) || [];
      setAllocations(alList);
      if (alList.length > 0 && !createForm.allocation_id) {
        setCreateForm((f) => ({ ...f, allocation_id: alList[0].id }));
      }
      setTenantsMap(Object.fromEntries((unwrapData(tRes) || []).map((t) => [t.id, t.full_name])));
    } catch (err) {
      setError(extractApiError(err, "Failed to load deposits").message);
    } finally {
      setLoading(false);
    }
  }, [page, createForm.allocation_id]);

  useEffect(() => {
    loadDeposits();
  }, [loadDeposits]);

  async function handleCreateDeposit(e) {
    e.preventDefault();
    if (!createForm.allocation_id) return;
    setSubmitting(true);
    try {
      await apiClient.post("/deposits", {
        allocation_id: createForm.allocation_id,
        agreed_amount: createForm.agreed_amount,
        collected_amount: createForm.collected_amount || "0.00",
        reference_number: createForm.reference_number.trim() || null,
      });
      showSuccess("Security deposit recorded");
      setCreateForm((f) => ({ ...f, reference_number: "" }));
      await loadDeposits();
    } catch (err) {
      showError(extractApiError(err, "Failed to create deposit").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmDeduction() {
    if (!deductModal.deposit) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/deposits/${deductModal.deposit.id}/deductions`, {
        amount: deductModal.amount,
        reason: deductModal.reason.trim(),
      });
      showSuccess("Deduction recorded");
      setDeductModal({ show: false, deposit: null, amount: "", reason: "" });
      await loadDeposits();
    } catch (err) {
      showError(extractApiError(err, "Deduction failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmRefund() {
    if (!refundModal.deposit) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/deposits/${refundModal.deposit.id}/refunds`, {
        amount: refundModal.amount,
        reason: refundModal.reason.trim(),
        override_active_stay: refundModal.override_active_stay,
      });
      showSuccess("Deposit refund processed");
      setRefundModal({
        show: false,
        deposit: null,
        amount: "",
        reason: "",
        override_active_stay: false,
      });
      await loadDeposits();
    } catch (err) {
      showError(extractApiError(err, "Deposit refund failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function viewLedger(deposit) {
    try {
      const res = await apiClient.get(`/deposits/${deposit.id}/transactions`);
      setLedgerView({ deposit, txns: unwrapData(res) || [] });
    } catch (err) {
      showError(extractApiError(err, "Failed to load transactions").message);
    }
  }

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Security Deposits</h1>

      <div className="card pgc-stat-card mb-4">
        <div className="card-header bg-white fw-semibold small">Record Security Deposit</div>
        <div className="card-body">
          <form onSubmit={handleCreateDeposit} className="row g-2 align-items-end">
            <div className="col-md-4">
              <FormField
                name="dep_alloc"
                label="Allocation"
                type="select"
                required
                className="mb-0"
                value={createForm.allocation_id}
                options={allocations.map((a) => ({
                  value: a.id,
                  label: `${tenantsMap[a.tenant_id] || "Tenant"} (${a.status})`,
                }))}
                onChange={(e) => setCreateForm((f) => ({ ...f, allocation_id: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="dep_agreed"
                label="Agreed"
                type="number"
                required
                className="mb-0"
                value={createForm.agreed_amount}
                onChange={(e) => setCreateForm((f) => ({ ...f, agreed_amount: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="dep_collected"
                label="Collected"
                type="number"
                className="mb-0"
                value={createForm.collected_amount}
                onChange={(e) => setCreateForm((f) => ({ ...f, collected_amount: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <FormField
                name="dep_ref"
                label="Reference"
                className="mb-0"
                value={createForm.reference_number}
                onChange={(e) => setCreateForm((f) => ({ ...f, reference_number: e.target.value }))}
              />
            </div>
            <div className="col-md-2">
              <button
                type="submit"
                className="btn btn-primary btn-sm w-100"
                disabled={submitting || !createForm.allocation_id}
              >
                Save Deposit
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
          {
            key: "tenant_id",
            label: "Tenant",
            render: (r) => tenantsMap[r.tenant_id] || r.tenant_id,
          },
          { key: "agreed_amount", label: "Agreed", render: (r) => formatINR(r.agreed_amount) },
          {
            key: "current_balance",
            label: "Available Balance",
            render: (r) => formatINR(r.current_balance),
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex flex-wrap gap-1">
                <button
                  type="button"
                  className="btn btn-sm btn-outline-secondary"
                  onClick={() => viewLedger(r)}
                >
                  Ledger
                </button>
                {Number(r.current_balance) > 0 ? (
                  <>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-warning"
                      onClick={() =>
                        setDeductModal({ show: true, deposit: r, amount: "", reason: "" })
                      }
                    >
                      Deduct
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger"
                      onClick={() =>
                        setRefundModal({
                          show: true,
                          deposit: r,
                          amount: String(r.current_balance),
                          reason: "",
                          override_active_stay: false,
                        })
                      }
                    >
                      Refund
                    </button>
                  </>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      {ledgerView.deposit ? (
        <div className="card pgc-stat-card mt-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>
              Deposit Ledger ({tenantsMap[ledgerView.deposit.tenant_id] || ledgerView.deposit.id})
            </strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close ledger"
              onClick={() => setLedgerView({ deposit: null, txns: [] })}
            />
          </div>
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Type</th>
                  <th>Amount</th>
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {ledgerView.txns.map((tx) => (
                  <tr key={tx.id}>
                    <td>{formatDateTime(tx.occurred_at)}</td>
                    <td>
                      <StatusBadge status={tx.txn_type} />
                    </td>
                    <td>{formatINR(tx.amount)}</td>
                    <td>{tx.notes || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <ConfirmModal
        show={deductModal.show}
        title="Record Deposit Deduction"
        message={`Deduct from deposit (available: ${formatINR(
          deductModal.deposit?.current_balance
        )})?`}
        confirmLabel="Apply Deduction"
        confirmVariant="warning"
        submitting={submitting}
        onConfirm={handleConfirmDeduction}
        onCancel={() => setDeductModal({ show: false, deposit: null, amount: "", reason: "" })}
      >
        <FormField
          name="deduct_amount"
          label="Deduction Amount"
          type="number"
          step="0.01"
          required
          value={deductModal.amount}
          onChange={(e) => setDeductModal((s) => ({ ...s, amount: e.target.value }))}
        />
        <FormField
          name="deduct_reason"
          label="Reason"
          required
          value={deductModal.reason}
          onChange={(e) => setDeductModal((s) => ({ ...s, reason: e.target.value }))}
        />
      </ConfirmModal>

      <ConfirmModal
        show={refundModal.show}
        title="Refund Security Deposit"
        message={`Refund deposit (available: ${formatINR(
          refundModal.deposit?.current_balance
        )})?`}
        confirmLabel="Confirm Refund"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={handleConfirmRefund}
        onCancel={() =>
          setRefundModal({
            show: false,
            deposit: null,
            amount: "",
            reason: "",
            override_active_stay: false,
          })
        }
      >
        <FormField
          name="dep_ref_amt"
          label="Refund Amount"
          type="number"
          step="0.01"
          required
          value={refundModal.amount}
          onChange={(e) => setRefundModal((s) => ({ ...s, amount: e.target.value }))}
        />
        <FormField
          name="dep_ref_reason"
          label="Refund Reason"
          required
          value={refundModal.reason}
          onChange={(e) => setRefundModal((s) => ({ ...s, reason: e.target.value }))}
        />
        <div className="form-check">
          <input
            id="override-active-stay"
            type="checkbox"
            className="form-check-input"
            checked={refundModal.override_active_stay}
            onChange={(e) =>
              setRefundModal((s) => ({ ...s, override_active_stay: e.target.checked }))
            }
          />
          <label htmlFor="override-active-stay" className="form-check-label small">
            Override active stay check (audit-logged)
          </label>
        </div>
      </ConfirmModal>
    </div>
  );
}
