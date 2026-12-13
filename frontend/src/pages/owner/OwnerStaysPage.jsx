import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

export default function OwnerStaysPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tenants, setTenants] = useState({});
  const [properties, setProperties] = useState({});

  const [checkoutModal, setCheckoutModal] = useState({
    show: false,
    allocation: null,
    end_date: new Date().toISOString().slice(0, 10),
    bed_status: "AVAILABLE",
  });
  const [submitting, setSubmitting] = useState(false);

  const loadAllocations = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/allocations", {
        params: { page, page_size: 10, status: statusFilter || undefined },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load allocations").message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadAllocations();
  }, [loadAllocations]);

  useEffect(() => {
    Promise.all([
      apiClient.get("/properties", { params: { page: 1, page_size: 100 } }),
      apiClient.get("/tenants", { params: { page: 1, page_size: 100 } }),
    ])
      .then(([pRes, tRes]) => {
        setProperties(Object.fromEntries((unwrapData(pRes) || []).map((p) => [p.id, p.name])));
        setTenants(Object.fromEntries((unwrapData(tRes) || []).map((t) => [t.id, t.full_name])));
      })
      .catch(() => {});
  }, []);

  async function handleCheckIn(allocation) {
    try {
      await apiClient.post(`/allocations/${allocation.id}/check-in`, {});
      showSuccess("Tenant checked in — allocation is now ACTIVE");
      await loadAllocations();
    } catch (err) {
      showError(extractApiError(err, "Check-in failed").message);
    }
  }

  async function handleConfirmCheckOut() {
    if (!checkoutModal.allocation) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/allocations/${checkoutModal.allocation.id}/check-out`, {
        end_date: checkoutModal.end_date || null,
        bed_status: checkoutModal.bed_status,
      });
      showSuccess("Tenant checked out and stay closed");
      setCheckoutModal({
        show: false,
        allocation: null,
        end_date: new Date().toISOString().slice(0, 10),
        bed_status: "AVAILABLE",
      });
      await loadAllocations();
    } catch (err) {
      showError(extractApiError(err, "Check-out failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Bed Allocations & Active Stays</h1>
        <select
          aria-label="Filter allocation status"
          className="form-select form-select-sm w-auto"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All Statuses</option>
          <option value="RESERVED">Reserved (Pending Check-In)</option>
          <option value="ACTIVE">Active</option>
          <option value="CLOSED">Closed</option>
        </select>
      </div>

      {error ? <div className="alert alert-danger">{error}</div> : null}

      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        emptyTitle="No bed allocations found"
        columns={[
          {
            key: "tenant_id",
            label: "Tenant",
            render: (r) => tenants[r.tenant_id] || r.tenant_id,
          },
          {
            key: "property_id",
            label: "Property",
            render: (r) => properties[r.property_id] || r.property_id,
          },
          {
            key: "dates",
            label: "Period",
            render: (r) =>
              `${formatDate(r.start_date)} -> ${r.end_date ? formatDate(r.end_date) : "Open"}`,
          },
          {
            key: "monthly_rent",
            label: "Monthly Rent",
            render: (r) => formatINR(r.monthly_rent),
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex gap-1">
                {r.status === "RESERVED" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => handleCheckIn(r)}
                  >
                    Check In
                  </button>
                ) : null}
                {r.status === "ACTIVE" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    onClick={() =>
                      setCheckoutModal({
                        show: true,
                        allocation: r,
                        end_date: new Date().toISOString().slice(0, 10),
                        bed_status: "AVAILABLE",
                      })
                    }
                  >
                    Check Out
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      <ConfirmModal
        show={checkoutModal.show}
        title="Confirm Check-Out"
        message="Close this active stay and update the bed status?"
        confirmLabel="Confirm Check-Out"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={handleConfirmCheckOut}
        onCancel={() =>
          setCheckoutModal((s) => ({ ...s, show: false, allocation: null }))
        }
      >
        <FormField
          name="checkout_date"
          label="Check-Out Date"
          type="date"
          value={checkoutModal.end_date}
          onChange={(e) => setCheckoutModal((s) => ({ ...s, end_date: e.target.value }))}
        />
        <FormField
          name="bed_status"
          label="Post Check-Out Bed Status"
          type="select"
          value={checkoutModal.bed_status}
          options={[
            { value: "AVAILABLE", label: "Available for Next Tenant" },
            { value: "MAINTENANCE", label: "Needs Maintenance" },
          ]}
          onChange={(e) => setCheckoutModal((s) => ({ ...s, bed_status: e.target.value }))}
        />
      </ConfirmModal>
    </div>
  );
}
