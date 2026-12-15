import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

export default function OwnerInquiriesPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [rejectModal, setRejectModal] = useState({ show: false, inquiry: null, notes: "" });
  const [convertState, setConvertState] = useState({
    show: false,
    inquiry: null,
    availableBeds: [],
    preferred_bed_id: "",
    requested_start_date: "",
    agreed_monthly_rent: "8000",
    agreed_deposit: "10000",
    notes: "",
  });

  const loadInquiries = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/inquiries", {
        params: { page, page_size: 10, status: statusFilter || undefined },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load booking enquiries").message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadInquiries();
  }, [loadInquiries]);

  async function handleStatusUpdate(inquiry, nextStatus, ownerNotes = null) {
    setSubmitting(true);
    try {
      await apiClient.patch(`/inquiries/${inquiry.id}`, {
        status: nextStatus,
        owner_notes: ownerNotes,
      });
      showSuccess(`Enquiry marked ${nextStatus}`);
      setRejectModal({ show: false, inquiry: null, notes: "" });
      await loadInquiries();
    } catch (err) {
      showError(extractApiError(err, "Failed to update enquiry").message);
    } finally {
      setSubmitting(false);
    }
  }

  async function openConvertPanel(inquiry) {
    const startDate = inquiry.preferred_move_in_date;
    setConvertState({
      show: true,
      inquiry,
      availableBeds: [],
      preferred_bed_id: "",
      requested_start_date: startDate,
      agreed_monthly_rent: "8000",
      agreed_deposit: "10000",
      notes: `Converted from enquiry (${inquiry.visitor_name})`,
    });
    try {
      const res = await apiClient.get(`/properties/${inquiry.property_id}/availability`, {
        params: {
          start_date: startDate,
          room_type: inquiry.preferred_room_type || undefined,
        },
      });
      const beds = unwrapData(res) || [];
      setConvertState((s) => ({
        ...s,
        availableBeds: beds,
        preferred_bed_id: beds[0]?.bed_id || "",
        agreed_monthly_rent: beds[0]?.monthly_rent ? String(beds[0].monthly_rent) : "8000",
      }));
    } catch (err) {
      showError(extractApiError(err, "Could not load available beds").message);
    }
  }

  async function handleConvertSubmit(e) {
    e.preventDefault();
    if (!convertState.inquiry) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/inquiries/${convertState.inquiry.id}/convert-booking`, {
        preferred_bed_id: convertState.preferred_bed_id || null,
        requested_start_date: convertState.requested_start_date,
        agreed_monthly_rent: convertState.agreed_monthly_rent,
        agreed_deposit: convertState.agreed_deposit || "0.00",
        notes: convertState.notes.trim() || null,
      });
      showSuccess("Booking draft created. Review and approve it under Bookings.");
      setConvertState((s) => ({ ...s, show: false, inquiry: null }));
      await loadInquiries();
    } catch (err) {
      showError(extractApiError(err, "Failed to convert enquiry to booking").message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 className="h4 fw-bold mb-0">Booking Enquiries</h1>
          <p className="small text-muted mb-0">
            Review visitor requests, contact applicants, and convert agreed stays into bookings.
          </p>
        </div>
        <div className="d-flex gap-2">
          <select
            aria-label="Filter enquiry status"
            className="form-select form-select-sm w-auto"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="NEW">New</option>
            <option value="CONTACTED">Contacted</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
            <option value="WITHDRAWN">Withdrawn</option>
            <option value="CONVERTED">Converted</option>
          </select>
          <Link to="/owner/bookings" className="btn btn-outline-primary btn-sm">
            Go to Bookings
          </Link>
        </div>
      </div>

      {convertState.show && convertState.inquiry ? (
        <div className="card pgc-stat-card border-primary mb-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>
              Convert Enquiry to Booking Draft: {convertState.inquiry.visitor_name}
            </strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close conversion panel"
              onClick={() => setConvertState((s) => ({ ...s, show: false, inquiry: null }))}
            />
          </div>
          <div className="card-body">
            <form onSubmit={handleConvertSubmit} className="row g-3 align-items-end">
              <div className="col-md-4">
                <FormField
                  name="conv_bed"
                  label="Available Bed (Validated)"
                  type="select"
                  className="mb-0"
                  value={convertState.preferred_bed_id}
                  options={[
                    { value: "", label: "Assign bed later on approval..." },
                    ...convertState.availableBeds.map((b) => ({
                      value: b.bed_id,
                      label: `Room ${b.room_number} / Bed ${b.bed_number} (${formatINR(
                        b.monthly_rent
                      )})`,
                    })),
                  ]}
                  onChange={(e) =>
                    setConvertState((s) => ({ ...s, preferred_bed_id: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-2">
                <FormField
                  name="conv_start"
                  label="Move-in Date"
                  type="date"
                  required
                  className="mb-0"
                  value={convertState.requested_start_date}
                  onChange={(e) =>
                    setConvertState((s) => ({ ...s, requested_start_date: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-2">
                <FormField
                  name="conv_rent"
                  label="Monthly Rent"
                  type="number"
                  required
                  className="mb-0"
                  value={convertState.agreed_monthly_rent}
                  onChange={(e) =>
                    setConvertState((s) => ({ ...s, agreed_monthly_rent: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-2">
                <FormField
                  name="conv_dep"
                  label="Deposit"
                  type="number"
                  className="mb-0"
                  value={convertState.agreed_deposit}
                  onChange={(e) =>
                    setConvertState((s) => ({ ...s, agreed_deposit: e.target.value }))
                  }
                />
              </div>
              <div className="col-md-2">
                <button type="submit" className="btn btn-primary w-100" disabled={submitting}>
                  {submitting ? "Creating..." : "Create Booking"}
                </button>
              </div>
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
        emptyTitle="No booking enquiries yet"
        emptyDescription="Visitor enquiries from your published PG listings will appear here."
        columns={[
          {
            key: "visitor_name",
            label: "Visitor",
            render: (r) => (
              <div>
                <div className="fw-semibold">{r.visitor_name}</div>
                <div className="small text-muted">
                  {r.visitor_phone} {r.visitor_email ? `(${r.visitor_email})` : ""}
                </div>
              </div>
            ),
          },
          {
            key: "property_name",
            label: "Property",
            render: (r) => r.property_name || r.property_id,
          },
          {
            key: "move_in",
            label: "Move-in / Room",
            render: (r) =>
              `${formatDate(r.preferred_move_in_date)} (${r.preferred_room_type || "Any"})`,
          },
          {
            key: "message",
            label: "Message",
            render: (r) => r.message || "-",
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex flex-wrap gap-1">
                {r.status === "NEW" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-secondary"
                    disabled={submitting}
                    onClick={() => handleStatusUpdate(r, "CONTACTED")}
                  >
                    Mark Contacted
                  </button>
                ) : null}
                {r.status === "NEW" || r.status === "CONTACTED" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-success"
                    disabled={submitting}
                    onClick={() => handleStatusUpdate(r, "APPROVED")}
                  >
                    Approve
                  </button>
                ) : null}
                {r.status !== "REJECTED" && r.status !== "CONVERTED" && r.status !== "WITHDRAWN" ? (
                  <>
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      disabled={submitting}
                      onClick={() => openConvertPanel(r)}
                    >
                      Convert to Booking
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger"
                      disabled={submitting}
                      onClick={() => setRejectModal({ show: true, inquiry: r, notes: "" })}
                    >
                      Reject
                    </button>
                  </>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      <ConfirmModal
        show={rejectModal.show}
        title="Reject Booking Enquiry"
        message={`Reject enquiry from ${rejectModal.inquiry?.visitor_name}?`}
        confirmLabel="Reject Enquiry"
        confirmVariant="danger"
        submitting={submitting}
        onConfirm={() =>
          handleStatusUpdate(rejectModal.inquiry, "REJECTED", rejectModal.notes.trim() || null)
        }
        onCancel={() => setRejectModal({ show: false, inquiry: null, notes: "" })}
      >
        <FormField
          name="reject_notes"
          label="Internal Notes (optional)"
          value={rejectModal.notes}
          onChange={(e) => setRejectModal((s) => ({ ...s, notes: e.target.value }))}
        />
      </ConfirmModal>
    </div>
  );
}
