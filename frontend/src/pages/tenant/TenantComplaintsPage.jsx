import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime } from "../../utils/formatters";

const CATEGORIES = [
  "PLUMBING",
  "ELECTRICAL",
  "CLEANING",
  "FOOD",
  "WIFI",
  "SECURITY",
  "NOISE",
  "OTHER",
];

const PRIORITIES = ["LOW", "MEDIUM", "HIGH", "URGENT"];

export default function TenantComplaintsPage() {
  const [stayOptions, setStayOptions] = useState([]);
  const [complaints, setComplaints] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [form, setForm] = useState({
    property_id: "",
    category: "PLUMBING",
    priority: "MEDIUM",
    title: "",
    description: "",
  });
  const { showSuccess, showError } = useToast();

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [optRes, listRes] = await Promise.all([
        apiClient.get("/complaints/stay-options"),
        apiClient.get("/complaints/me", { params: { page: 1, page_size: 50 } }),
      ]);
      const opts = unwrapData(optRes) || [];
      setStayOptions(opts);
      setForm((prev) => ({
        ...prev,
        property_id: prev.property_id || opts[0]?.property_id || "",
      }));
      const env = unwrapEnvelope(listRes);
      setComplaints(env.data || []);
    } catch (err) {
      setError(extractApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    try {
      await apiClient.post("/complaints", {
        property_id: form.property_id || undefined,
        category: form.category,
        priority: form.priority,
        title: form.title,
        description: form.description,
      });
      showSuccess("Complaint submitted to property owner.");
      setForm((prev) => ({ ...prev, title: "", description: "" }));
      await loadData();
    } catch (err) {
      const parsed = extractApiError(err);
      setFieldErrors(parsed.fieldErrors || {});
      showError(parsed.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading complaints..." />;

  return (
    <div>
      <h1 className="h4 fw-bold mb-1">My Complaints</h1>
      <p className="text-muted small mb-4">
        Report maintenance or facility issues to your PG owner and follow status updates.
      </p>

      {error ? <div className="alert alert-danger small">{error}</div> : null}

      {stayOptions.length === 0 ? (
        <EmptyState
          title="No active or reserved stay found"
          description="You can submit maintenance complaints once your PG stay booking is reserved or active."
          action={
            <Link to="/pgs" className="btn btn-primary btn-sm">
              Find a PG
            </Link>
          }
        />
      ) : (
        <div className="card pgc-stat-card mb-4">
          <div className="card-header bg-white fw-semibold">Submit a Complaint</div>
          <div className="card-body">
            <form onSubmit={handleSubmit}>
              <div className="row g-3">
                {stayOptions.length > 1 ? (
                  <div className="col-md-6">
                    <label htmlFor="cmp-property" className="form-label fw-medium">
                      Property
                    </label>
                    <select
                      id="cmp-property"
                      className="form-select"
                      value={form.property_id}
                      onChange={(e) => setForm((f) => ({ ...f, property_id: e.target.value }))}
                    >
                      {stayOptions.map((opt) => (
                        <option key={opt.property_id} value={opt.property_id}>
                          {opt.property_name} {opt.room_number ? `(Room ${opt.room_number})` : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
                <div className="col-md-3">
                  <label htmlFor="cmp-category" className="form-label fw-medium">
                    Category
                  </label>
                  <select
                    id="cmp-category"
                    className="form-select"
                    value={form.category}
                    onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="col-md-3">
                  <label htmlFor="cmp-priority" className="form-label fw-medium">
                    Priority
                  </label>
                  <select
                    id="cmp-priority"
                    className="form-select"
                    value={form.priority}
                    onChange={(e) => setForm((f) => ({ ...f, priority: e.target.value }))}
                  >
                    {PRIORITIES.map((p) => (
                      <option key={p} value={p}>
                        {p}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="col-12">
                  <FormField
                    name="title"
                    label="Subject"
                    required
                    value={form.title}
                    error={fieldErrors.title}
                    placeholder="Short summary of the issue"
                    onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
                  />
                </div>
                <div className="col-12">
                  <FormField
                    name="description"
                    label="Details"
                    as="textarea"
                    required
                    value={form.description}
                    error={fieldErrors.description}
                    placeholder="Describe the issue and location"
                    onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  />
                </div>
                <div className="col-12">
                  <button type="submit" className="btn btn-primary" disabled={submitting}>
                    {submitting ? "Submitting..." : "Submit Complaint"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {complaints.length === 0 ? (
        stayOptions.length > 0 ? (
          <EmptyState
            title="No complaints filed"
            description="Any maintenance or operational complaints you submit will appear here with full owner response history."
          />
        ) : null
      ) : (
        <div className="d-flex flex-column gap-3">
          {complaints.map((c) => (
            <div key={c.id} className="card pgc-stat-card">
              <div className="card-body">
                <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                  <div>
                    <h2 className="h6 fw-bold mb-1">{c.title}</h2>
                    <div className="small text-muted">
                      {c.property_name || "PG Property"}
                      {c.room_number ? ` | Room ${c.room_number}` : ""} | {c.category} | Priority:{" "}
                      {c.priority}
                    </div>
                  </div>
                  <div className="d-flex align-items-center gap-2">
                    <StatusBadge status={c.status} />
                    <span className="small text-muted">{formatDateTime(c.created_at)}</span>
                  </div>
                </div>
                <p className="small mb-3">{c.description}</p>
                {c.updates?.length ? (
                  <div className="border-top pt-2">
                    <div className="small fw-semibold mb-2">Status & Response History</div>
                    <ul className="list-unstyled mb-0 d-flex flex-column gap-1 small">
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
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
