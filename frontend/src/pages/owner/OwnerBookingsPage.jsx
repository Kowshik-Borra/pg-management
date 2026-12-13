import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

export default function OwnerBookingsPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [properties, setProperties] = useState([]);
  const [tenants, setTenants] = useState([]);
  const [beds, setBeds] = useState([]);

  const [showForm, setShowForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [form, setForm] = useState({
    property_id: "",
    tenant_id: "",
    preferred_bed_id: "",
    requested_start_date: new Date().toISOString().slice(0, 10),
    requested_end_date: "",
    agreed_monthly_rent: "8000",
    agreed_deposit: "10000",
    notes: "",
  });

  const [cancelState, setCancelState] = useState({ show: false, booking: null, reason: "" });

  const loadBookings = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/bookings", {
        params: { page, page_size: 10, status: statusFilter || undefined },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load bookings").message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  useEffect(() => {
    Promise.all([
      apiClient.get("/properties", { params: { page: 1, page_size: 100 } }),
      apiClient.get("/tenants", { params: { page: 1, page_size: 100 } }),
    ])
      .then(([pRes, tRes]) => {
        const pList = unwrapData(pRes) || [];
        const tList = unwrapData(tRes) || [];
        setProperties(pList);
        setTenants(tList);
        if (pList.length > 0) setForm((f) => ({ ...f, property_id: pList[0].id }));
        if (tList.length > 0) setForm((f) => ({ ...f, tenant_id: tList[0].id }));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!form.property_id) return;
    apiClient
      .get(`/properties/${form.property_id}/availability`, {
        params: { start_date: form.requested_start_date || new Date().toISOString().slice(0, 10) },
      })
      .then((res) => setBeds(unwrapData(res) || []))
      .catch(() => setBeds([]));
  }, [form.property_id, form.requested_start_date]);

  async function handleCreateBooking(e) {
    e.preventDefault();
    setFormError("");
    setSubmitting(true);
    try {
      await apiClient.post("/bookings", {
        property_id: form.property_id,
        tenant_id: form.tenant_id,
        preferred_bed_id: form.preferred_bed_id || null,
        requested_start_date: form.requested_start_date,
        requested_end_date: form.requested_end_date || null,
        agreed_monthly_rent: form.agreed_monthly_rent,
        agreed_deposit: form.agreed_deposit || "0.00",
        notes: form.notes.trim() || null,
      });
      showSuccess("Booking created (PENDING)");
      setShowForm(false);
      await loadBookings();
    } catch (err) {
      setFormError(extractApiError(err, "Failed to create booking").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleApprove(booking) {
    try {
      await apiClient.patch(`/bookings/${booking.id}/approve`, {
        bed_id: booking.preferred_bed_id || undefined,
      });
      showSuccess("Booking approved & bed reserved (allocation pending check-in)");
      await loadBookings();
    } catch (err) {
      showError(extractApiError(err, "Failed to approve booking").message);
    }
  }

  async function handleCancel() {
    if (!cancelState.booking) return;
    setSubmitting(true);
    try {
      await apiClient.patch(`/bookings/${cancelState.booking.id}/cancel`, {
        reason: cancelState.reason.trim() || null,
      });
      showSuccess("Booking cancelled");
      setCancelState({ show: false, booking: null, reason: "" });
      await loadBookings();
    } catch (err) {
      showError(extractApiError(err, "Failed to cancel booking").message);
    } finally {
      setSubmitting(false);
    }
  }

  const propertyMap = Object.fromEntries(properties.map((p) => [p.id, p.name]));
  const tenantMap = Object.fromEntries(tenants.map((t) => [t.id, t.full_name]));

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Bookings</h1>
        <div className="d-flex gap-2">
          <select
            aria-label="Filter booking status"
            className="form-select form-select-sm w-auto"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="PENDING">Pending</option>
            <option value="CONFIRMED">Confirmed</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => setShowForm((v) => !v)}
          >
            + New Booking
          </button>
        </div>
      </div>

      {showForm ? (
        <div className="card pgc-stat-card mb-4">
          <div className="card-header bg-white fw-semibold">Create Booking</div>
          <div className="card-body">
            {formError ? <div className="alert alert-danger py-2 small">{formError}</div> : null}
            <form onSubmit={handleCreateBooking}>
              <div className="row">
                <div className="col-md-4">
                  <FormField
                    name="property_id"
                    label="Property"
                    type="select"
                    required
                    value={form.property_id}
                    options={properties.map((p) => ({ value: p.id, label: p.name }))}
                    onChange={(e) => setForm((f) => ({ ...f, property_id: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="tenant_id"
                    label="Tenant"
                    type="select"
                    required
                    value={form.tenant_id}
                    options={tenants.map((t) => ({ value: t.id, label: t.full_name }))}
                    onChange={(e) => setForm((f) => ({ ...f, tenant_id: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="preferred_bed_id"
                    label="Preferred Bed"
                    type="select"
                    value={form.preferred_bed_id}
                    options={[
                      { value: "", label: "Select available bed..." },
                      ...beds.map((b) => ({
                        value: b.bed_id,
                        label: `Room ${b.room_number} - Bed ${b.bed_number} (${formatINR(b.monthly_rent)})`,
                      })),
                    ]}
                    onChange={(e) => setForm((f) => ({ ...f, preferred_bed_id: e.target.value }))}
                  />
                </div>
                <div className="col-md-3">
                  <FormField
                    name="requested_start_date"
                    label="Start Date"
                    type="date"
                    required
                    value={form.requested_start_date}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, requested_start_date: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-3">
                  <FormField
                    name="requested_end_date"
                    label="End Date (optional)"
                    type="date"
                    value={form.requested_end_date}
                    onChange={(e) => setForm((f) => ({ ...f, requested_end_date: e.target.value }))}
                  />
                </div>
                <div className="col-md-3">
                  <FormField
                    name="agreed_monthly_rent"
                    label="Monthly Rent"
                    type="number"
                    required
                    value={form.agreed_monthly_rent}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, agreed_monthly_rent: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-3">
                  <FormField
                    name="agreed_deposit"
                    label="Agreed Deposit"
                    type="number"
                    value={form.agreed_deposit}
                    onChange={(e) => setForm((f) => ({ ...f, agreed_deposit: e.target.value }))}
                  />
                </div>
              </div>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Creating..." : "Create Booking"}
              </button>
            </form>
          </div>
        </div>
      ) : null}

      {error ? <div className="alert alert-danger">{error}</div> : null}

      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        emptyTitle="No bookings found"
        columns={[
          {
            key: "tenant",
            label: "Tenant",
            render: (r) => tenantMap[r.tenant_id] || r.tenant_id,
          },
          {
            key: "property",
            label: "Property",
            render: (r) => propertyMap[r.property_id] || r.property_id,
          },
          {
            key: "dates",
            label: "Stay Dates",
            render: (r) =>
              `${formatDate(r.requested_start_date)} -> ${
                r.requested_end_date ? formatDate(r.requested_end_date) : "Open"
              }`,
          },
          {
            key: "rent",
            label: "Rent / Deposit",
            render: (r) =>
              `${formatINR(r.agreed_monthly_rent)} / ${formatINR(r.agreed_deposit)}`,
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex gap-1">
                {r.status === "PENDING" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-success"
                    onClick={() => handleApprove(r)}
                  >
                    Approve
                  </button>
                ) : null}
                {r.status === "PENDING" || r.status === "CONFIRMED" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    onClick={() => setCancelState({ show: true, booking: r, reason: "" })}
                  >
                    Cancel
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      <ConfirmModal
        show={cancelState.show}
        title="Cancel Booking"
        message="Cancel this booking and release any reserved bed allocation?"
        confirmLabel="Cancel Booking"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={handleCancel}
        onCancel={() => setCancelState({ show: false, booking: null, reason: "" })}
      >
        <FormField
          name="cancel_reason"
          label="Reason (optional)"
          value={cancelState.reason}
          onChange={(e) => setCancelState((s) => ({ ...s, reason: e.target.value }))}
        />
      </ConfirmModal>
    </div>
  );
}
