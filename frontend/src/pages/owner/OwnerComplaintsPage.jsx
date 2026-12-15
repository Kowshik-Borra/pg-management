import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapEnvelope } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime } from "../../utils/formatters";

const NEXT_STATUS = {
  OPEN: { value: "IN_PROGRESS", label: "Mark In Progress" },
  IN_PROGRESS: { value: "RESOLVED", label: "Mark Resolved" },
  RESOLVED: { value: "CLOSED", label: "Close Complaint" },
};

export default function OwnerComplaintsPage() {
  const [items, setItems] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [comments, setComments] = useState({});
  const [busyId, setBusyId] = useState(null);
  const { showSuccess, showError } = useToast();

  const loadComplaints = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = { page: 1, page_size: 50 };
      if (statusFilter) params.status = statusFilter;
      const res = await apiClient.get("/complaints", { params });
      setItems(unwrapEnvelope(res).data || []);
    } catch (err) {
      setError(extractApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadComplaints();
  }, [loadComplaints]);

  const handleUpdate = async (complaint, nextStatus) => {
    const comment = (comments[complaint.id] || "").trim();
    if (!nextStatus && !comment) {
      showError("Enter a response comment or advance the status.");
      return;
    }
    setBusyId(complaint.id);
    try {
      await apiClient.patch(`/complaints/${complaint.id}`, {
        status: nextStatus || undefined,
        comment: comment || undefined,
      });
      showSuccess("Complaint updated.");
      setComments((prev) => ({ ...prev, [complaint.id]: "" }));
      await loadComplaints();
    } catch (err) {
      showError(extractApiError(err).message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 className="h4 fw-bold mb-1">Resident Complaints</h1>
          <p className="text-muted small mb-0">
            Track maintenance requests across your properties, add updates, and resolve issues.
          </p>
        </div>
        <select
          className="form-select form-select-sm"
          aria-label="Filter complaints by status"
          style={{ width: "auto" }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="OPEN">OPEN</option>
          <option value="IN_PROGRESS">IN PROGRESS</option>
          <option value="RESOLVED">RESOLVED</option>
          <option value="CLOSED">CLOSED</option>
        </select>
      </div>

      {error ? <div className="alert alert-danger small">{error}</div> : null}

      {loading ? (
        <LoadingSpinner label="Loading resident complaints..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No complaints found"
          description="Complaints submitted by residents in your properties will appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-3">
          {items.map((c) => {
            const transition = NEXT_STATUS[c.status];
            return (
              <div key={c.id} className="card pgc-stat-card">
                <div className="card-body">
                  <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                    <div>
                      <h2 className="h6 fw-bold mb-1">{c.title}</h2>
                      <div className="small text-muted">
                        {c.property_name || "Property"}
                        {c.room_number ? ` | Room ${c.room_number}` : ""} | Resident:{" "}
                        {c.tenant_name || "Tenant"} | {c.category} | Priority: {c.priority}
                      </div>
                    </div>
                    <div className="d-flex align-items-center gap-2">
                      <StatusBadge status={c.status} />
                      <span className="small text-muted">{formatDateTime(c.created_at)}</span>
                    </div>
                  </div>
                  <p className="small mb-3">{c.description}</p>

                  {c.updates?.length ? (
                    <div className="border-top pt-2 mb-3">
                      <div className="small fw-semibold mb-1">Timeline</div>
                      <ul className="list-unstyled mb-0 small d-flex flex-column gap-1">
                        {c.updates.map((u) => (
                          <li key={u.id} className="text-muted">
                            <span className="fw-medium text-dark">
                              {u.old_status ? `${u.old_status} -> ${u.new_status}` : u.new_status}
                            </span>{" "}
                            by {u.updated_by_name || "System"} ({formatDateTime(u.created_at)})
                            {u.comment ? `: ${u.comment}` : ""}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {c.status !== "CLOSED" ? (
                    <div className="d-flex flex-wrap gap-2 align-items-center">
                      <input
                        type="text"
                        className="form-control form-control-sm"
                        style={{ maxWidth: 360 }}
                        placeholder="Add owner response or note..."
                        aria-label={`Response for ${c.title}`}
                        value={comments[c.id] || ""}
                        onChange={(e) =>
                          setComments((prev) => ({ ...prev, [c.id]: e.target.value }))
                        }
                      />
                      <button
                        type="button"
                        className="btn btn-sm btn-outline-secondary"
                        disabled={busyId === c.id}
                        onClick={() => handleUpdate(c, null)}
                      >
                        Post Reply
                      </button>
                      {transition ? (
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          disabled={busyId === c.id}
                          onClick={() => handleUpdate(c, transition.value)}
                        >
                          {transition.label}
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
