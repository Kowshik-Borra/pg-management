import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

const EMPTY_TENANT = {
  full_name: "",
  email: "",
  phone: "",
  emergency_contact_name: "",
  emergency_contact_phone: "",
  id_proof_type: "AADHAAR",
  id_proof_last4: "",
  id_proof_doc_ref: "",
  occupation: "",
  permanent_address: "",
};

export default function OwnerTenantsPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_TENANT);
  const [formError, setFormError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [activationInfo, setActivationInfo] = useState(null);
  const [staysModal, setStaysModal] = useState({ tenant: null, stays: [] });

  const loadTenants = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/tenants", { params: { page, page_size: 10 } });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load tenants").message);
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => {
    loadTenants();
  }, [loadTenants]);

  function openCreate() {
    setEditingId(null);
    setForm(EMPTY_TENANT);
    setFormError("");
    setFieldErrors({});
    setActivationInfo(null);
    setShowForm(true);
  }

  function openEdit(t) {
    setEditingId(t.id);
    setForm({
      full_name: t.full_name || "",
      email: t.email || "",
      phone: t.phone || "",
      emergency_contact_name: t.emergency_contact_name || "",
      emergency_contact_phone: t.emergency_contact_phone || "",
      id_proof_type: t.id_proof_type || "AADHAAR",
      id_proof_last4: t.id_proof_last4 || "",
      id_proof_doc_ref: t.id_proof_doc_ref || "",
      occupation: t.occupation || "",
      permanent_address: t.permanent_address || "",
    });
    setFormError("");
    setFieldErrors({});
    setShowForm(true);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFormError("");
    setFieldErrors({});
    setSubmitting(true);
    try {
      const payload = {
        full_name: form.full_name.trim(),
        email: form.email.trim() || null,
        phone: form.phone.trim(),
        emergency_contact_name: form.emergency_contact_name.trim() || null,
        emergency_contact_phone: form.emergency_contact_phone.trim() || null,
        id_proof_type: form.id_proof_type || null,
        id_proof_last4: form.id_proof_last4.trim() || null,
        id_proof_doc_ref: form.id_proof_doc_ref.trim() || null,
        occupation: form.occupation.trim() || null,
        permanent_address: form.permanent_address.trim() || null,
      };
      if (editingId) {
        await apiClient.put(`/tenants/${editingId}`, payload);
        showSuccess("Tenant updated");
      } else {
        const res = await apiClient.post("/tenants", payload);
        const created = unwrapData(res);
        showSuccess("Tenant registered");
        if (created?.activation_required && created?.activation_token) {
          setActivationInfo({
            email: created.email,
            token: created.activation_token,
            path: created.activation_path || `/activate-tenant?token=${created.activation_token}`,
          });
        }
      }
      setShowForm(false);
      await loadTenants();
    } catch (err) {
      const parsed = extractApiError(err, "Failed to save tenant");
      setFormError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  async function viewStays(tenant) {
    try {
      const res = await apiClient.get(`/tenants/${tenant.id}/stays`);
      setStaysModal({ tenant, stays: unwrapData(res) || [] });
    } catch (err) {
      showError(extractApiError(err, "Failed to load stay history").message);
    }
  }

  async function handleIssueInvite(tenant) {
    try {
      const res = await apiClient.post(`/tenants/${tenant.id}/activation-invite`);
      const data = unwrapData(res);
      setActivationInfo({
        email: data.email,
        token: data.activation_token,
        path: data.activation_path,
      });
      showSuccess(`Activation link ready for ${data.email}`);
    } catch (err) {
      showError(extractApiError(err, "Failed to generate invite link").message);
    }
  }

  function handleCopyInviteLink() {
    if (!activationInfo?.path) return;
    const fullUrl = `${window.location.origin}${activationInfo.path}`;
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(fullUrl);
      showSuccess("Activation link copied to clipboard");
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Tenants</h1>
        <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
          + Register Tenant
        </button>
      </div>

      {activationInfo ? (
        <div className="alert alert-info d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <strong>Tenant Activation Link Ready</strong> for {activationInfo.email}. Share this
            direct setup link so the tenant can set a password and sign in:
            <div className="mt-1">
              <code>
                {activationInfo.path
                  ? `${window.location.origin}${activationInfo.path}`
                  : activationInfo.token}
              </code>
            </div>
          </div>
          {activationInfo.path ? (
            <button
              type="button"
              className="btn btn-sm btn-outline-primary"
              onClick={handleCopyInviteLink}
            >
              Copy Invite Link
            </button>
          ) : null}
        </div>
      ) : null}

      {showForm ? (
        <div className="card pgc-stat-card mb-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>{editingId ? "Edit Tenant" : "Register Tenant"}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close tenant form"
              onClick={() => setShowForm(false)}
            />
          </div>
          <div className="card-body">
            {formError ? <div className="alert alert-danger py-2 small">{formError}</div> : null}
            <form onSubmit={handleSubmit}>
              <div className="row">
                <div className="col-md-4">
                  <FormField
                    name="full_name"
                    label="Full Name"
                    required
                    value={form.full_name}
                    error={fieldErrors.full_name}
                    onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="email"
                    label="Email"
                    type="email"
                    value={form.email}
                    error={fieldErrors.email}
                    onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="phone"
                    label="Phone"
                    required
                    value={form.phone}
                    error={fieldErrors.phone}
                    onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="id_proof_type"
                    label="ID Document Type"
                    type="select"
                    value={form.id_proof_type}
                    options={[
                      { value: "AADHAAR", label: "Aadhaar (Last 4 only)" },
                      { value: "PAN", label: "PAN (Last 4 only)" },
                      { value: "PASSPORT", label: "Passport (Last 4 only)" },
                      { value: "DRIVING_LICENSE", label: "Driving License (Last 4 only)" },
                    ]}
                    onChange={(e) => setForm((f) => ({ ...f, id_proof_type: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="id_proof_last4"
                    label="ID Last 4 Characters"
                    value={form.id_proof_last4}
                    error={fieldErrors.id_proof_last4}
                    helpText="Never store full Aadhaar or PAN numbers"
                    onChange={(e) => setForm((f) => ({ ...f, id_proof_last4: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="id_proof_doc_ref"
                    label="ID File Reference (optional)"
                    value={form.id_proof_doc_ref}
                    onChange={(e) => setForm((f) => ({ ...f, id_proof_doc_ref: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="emergency_contact_name"
                    label="Emergency Contact Name"
                    value={form.emergency_contact_name}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, emergency_contact_name: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="emergency_contact_phone"
                    label="Emergency Contact Phone"
                    value={form.emergency_contact_phone}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, emergency_contact_phone: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="occupation"
                    label="Occupation"
                    value={form.occupation}
                    onChange={(e) => setForm((f) => ({ ...f, occupation: e.target.value }))}
                  />
                </div>
                <div className="col-12">
                  <FormField
                    name="permanent_address"
                    label="Permanent Address"
                    value={form.permanent_address}
                    onChange={(e) => setForm((f) => ({ ...f, permanent_address: e.target.value }))}
                  />
                </div>
              </div>
              <div className="d-flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? "Saving..." : editingId ? "Update Tenant" : "Register Tenant"}
                </button>
                <button
                  type="button"
                  className="btn btn-outline-secondary"
                  onClick={() => setShowForm(false)}
                >
                  Cancel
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
        emptyTitle="No tenants registered"
        columns={[
          {
            key: "full_name",
            label: "Tenant",
            render: (r) => (
              <div>
                <div className="fw-semibold">{r.full_name}</div>
                <div className="small text-muted">{r.email || "No email"}</div>
              </div>
            ),
          },
          { key: "phone", label: "Phone" },
          {
            key: "id_proof",
            label: "ID Metadata",
            render: (r) =>
              r.id_proof_type ? `${r.id_proof_type} ****${r.id_proof_last4 || "----"}` : "-",
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex flex-wrap gap-1">
                <button
                  type="button"
                  className="btn btn-sm btn-outline-primary"
                  onClick={() => openEdit(r)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-outline-secondary"
                  onClick={() => viewStays(r)}
                >
                  Stay History
                </button>
                {r.activation_required ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-warning"
                    onClick={() => handleIssueInvite(r)}
                  >
                    Invite Link
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      {staysModal.tenant ? (
        <div className="card pgc-stat-card mt-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>Stay History: {staysModal.tenant.full_name}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close stay history"
              onClick={() => setStaysModal({ tenant: null, stays: [] })}
            />
          </div>
          <div className="card-body">
            {staysModal.stays.length === 0 ? (
              <p className="text-muted small mb-0">No stays found for this tenant.</p>
            ) : (
              <div className="table-responsive">
                <table className="table table-sm mb-0">
                  <thead>
                    <tr>
                      <th>Property</th>
                      <th>Room / Bed</th>
                      <th>Start</th>
                      <th>End</th>
                      <th>Rent</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {staysModal.stays.map((st) => (
                      <tr key={st.allocation_id}>
                        <td>{st.property_name}</td>
                        <td>
                          Room {st.room_number} / Bed {st.bed_number}
                        </td>
                        <td>{formatDate(st.start_date)}</td>
                        <td>{st.end_date ? formatDate(st.end_date) : "Open"}</td>
                        <td>{formatINR(st.monthly_rent)}</td>
                        <td>
                          <StatusBadge status={st.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
