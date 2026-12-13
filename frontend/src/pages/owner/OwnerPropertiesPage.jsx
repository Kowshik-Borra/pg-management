import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import PropertyMap from "../../components/PropertyMap";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError } from "../../utils/formatters";

const EMPTY_FORM = {
  name: "",
  property_type: "CO_LIVING",
  address_line1: "",
  address_line2: "",
  city: "",
  state: "",
  pincode: "",
  latitude: "",
  longitude: "",
  description: "",
  house_rules_text: "",
};

export default function OwnerPropertiesPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const [selectedProperty, setSelectedProperty] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const [caption, setCaption] = useState("");
  const [uploading, setUploading] = useState(false);

  const [confirmState, setConfirmState] = useState({ show: false, action: null, property: null });

  const loadProperties = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/properties", {
        params: {
          page,
          page_size: 10,
          q: q.trim() || undefined,
          status: statusFilter || undefined,
        },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load properties").message);
    } finally {
      setLoading(false);
    }
  }, [page, q, statusFilter]);

  useEffect(() => {
    loadProperties();
  }, [loadProperties]);

  function openCreateForm() {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setFormError("");
    setFieldErrors({});
    setShowForm(true);
  }

  function openEditForm(prop) {
    setEditingId(prop.id);
    setForm({
      name: prop.name || "",
      property_type: prop.property_type || "CO_LIVING",
      address_line1: prop.address_line1 || "",
      address_line2: prop.address_line2 || "",
      city: prop.city || "",
      state: prop.state || "",
      pincode: prop.pincode || "",
      latitude: prop.latitude ?? "",
      longitude: prop.longitude ?? "",
      description: prop.description || "",
      house_rules_text: Array.isArray(prop.house_rules) ? prop.house_rules.join("\n") : "",
    });
    setFormError("");
    setFieldErrors({});
    setShowForm(true);
  }

  function validateForm() {
    const errs = {};
    if (!form.name.trim()) errs.name = "Property name is required";
    if (!form.address_line1.trim()) errs.address_line1 = "Address line 1 is required";
    if (!form.city.trim()) errs.city = "City is required";
    if (!form.state.trim()) errs.state = "State is required";
    if (!form.pincode.trim()) errs.pincode = "Pincode is required";
    const hasLat = String(form.latitude).trim() !== "";
    const hasLng = String(form.longitude).trim() !== "";
    if (hasLat !== hasLng) {
      errs.latitude = "Provide both latitude and longitude, or leave both blank";
      errs.longitude = "Provide both latitude and longitude, or leave both blank";
    }
    return errs;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setFormError("");
    const clientErrs = validateForm();
    if (Object.keys(clientErrs).length > 0) {
      setFieldErrors(clientErrs);
      return;
    }
    setFieldErrors({});
    setSubmitting(true);
    try {
      const payload = {
        name: form.name.trim(),
        property_type: form.property_type,
        address_line1: form.address_line1.trim(),
        address_line2: form.address_line2.trim() || null,
        city: form.city.trim(),
        state: form.state.trim(),
        pincode: form.pincode.trim(),
        latitude: String(form.latitude).trim() === "" ? null : String(form.latitude).trim(),
        longitude: String(form.longitude).trim() === "" ? null : String(form.longitude).trim(),
        description: form.description.trim() || null,
        house_rules: form.house_rules_text
          .split(/\r?\n/)
          .map((s) => s.trim())
          .filter(Boolean),
      };
      if (editingId) {
        await apiClient.put(`/properties/${editingId}`, payload);
        showSuccess("Property updated");
      } else {
        await apiClient.post("/properties", payload);
        showSuccess("Property created");
      }
      setShowForm(false);
      setForm(EMPTY_FORM);
      await loadProperties();
    } catch (err) {
      const parsed = extractApiError(err, "Failed to save property");
      setFormError(parsed.message);
      setFieldErrors(parsed.fieldErrors);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatusChange(prop, nextStatus) {
    try {
      await apiClient.patch(`/properties/${prop.id}/status`, { status: nextStatus });
      showSuccess(`Property status set to ${nextStatus}`);
      setConfirmState({ show: false, action: null, property: null });
      await loadProperties();
    } catch (err) {
      showError(extractApiError(err, "Failed to change property status").message);
    }
  }

  async function handleDeleteProperty(prop) {
    try {
      await apiClient.delete(`/properties/${prop.id}`);
      showSuccess("Draft property deleted");
      setConfirmState({ show: false, action: null, property: null });
      await loadProperties();
    } catch (err) {
      showError(extractApiError(err, "Failed to delete property").message);
    }
  }

  async function openImagesModal(prop) {
    try {
      const res = await apiClient.get(`/properties/${prop.id}`);
      setSelectedProperty(unwrapData(res));
    } catch (err) {
      showError(extractApiError(err, "Failed to load property details").message);
    }
  }

  async function handleUploadImage(e) {
    e.preventDefault();
    if (!selectedProperty || !uploadFile) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", uploadFile);
      if (caption.trim()) fd.append("caption", caption.trim());
      fd.append("is_primary", String((selectedProperty.images || []).length === 0));
      await apiClient.post(`/properties/${selectedProperty.id}/images`, fd, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      showSuccess("Image uploaded");
      setUploadFile(null);
      setCaption("");
      await openImagesModal(selectedProperty);
      await loadProperties();
    } catch (err) {
      showError(extractApiError(err, "Image upload failed").message);
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteImage(imageId) {
    if (!selectedProperty) return;
    try {
      await apiClient.delete(`/properties/${selectedProperty.id}/images/${imageId}`);
      showSuccess("Image removed");
      await openImagesModal(selectedProperty);
    } catch (err) {
      showError(extractApiError(err, "Failed to remove image").message);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Properties</h1>
        <button type="button" className="btn btn-primary btn-sm" onClick={openCreateForm}>
          + New Property
        </button>
      </div>

      <div className="row g-2 mb-3">
        <div className="col-sm-6 col-md-4">
          <input
            type="search"
            aria-label="Search properties"
            className="form-control form-control-sm"
            placeholder="Search by name or city..."
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="col-sm-6 col-md-3">
          <select
            aria-label="Filter property status"
            className="form-select form-select-sm"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="DRAFT">Draft</option>
            <option value="ACTIVE">Active</option>
            <option value="ARCHIVED">Archived</option>
          </select>
        </div>
      </div>

      {showForm ? (
        <div className="card pgc-stat-card mb-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>{editingId ? "Edit Property" : "Create Property"}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close form"
              onClick={() => setShowForm(false)}
            />
          </div>
          <div className="card-body">
            {formError ? (
              <div className="alert alert-danger py-2 small" role="alert">
                {formError}
              </div>
            ) : null}
            <form onSubmit={handleSubmit} noValidate>
              <div className="row">
                <div className="col-md-6">
                  <FormField
                    name="name"
                    label="Property Name"
                    required
                    value={form.name}
                    error={fieldErrors.name}
                    onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="property_type"
                    label="Property Type"
                    type="select"
                    value={form.property_type}
                    error={fieldErrors.property_type}
                    options={[
                      { value: "CO_LIVING", label: "Co-Living" },
                      { value: "MENS", label: "Men's PG" },
                      { value: "WOMENS", label: "Women's PG" },
                    ]}
                    onChange={(e) => setForm((f) => ({ ...f, property_type: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="address_line1"
                    label="Address Line 1"
                    required
                    value={form.address_line1}
                    error={fieldErrors.address_line1}
                    onChange={(e) => setForm((f) => ({ ...f, address_line1: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="address_line2"
                    label="Address Line 2"
                    value={form.address_line2}
                    error={fieldErrors.address_line2}
                    onChange={(e) => setForm((f) => ({ ...f, address_line2: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="city"
                    label="City"
                    required
                    value={form.city}
                    error={fieldErrors.city}
                    onChange={(e) => setForm((f) => ({ ...f, city: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="state"
                    label="State"
                    required
                    value={form.state}
                    error={fieldErrors.state}
                    onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
                  />
                </div>
                <div className="col-md-4">
                  <FormField
                    name="pincode"
                    label="Pincode"
                    required
                    value={form.pincode}
                    error={fieldErrors.pincode}
                    onChange={(e) => setForm((f) => ({ ...f, pincode: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="latitude"
                    label="Latitude (optional)"
                    value={form.latitude}
                    error={fieldErrors.latitude}
                    onChange={(e) => setForm((f) => ({ ...f, latitude: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="longitude"
                    label="Longitude (optional)"
                    value={form.longitude}
                    error={fieldErrors.longitude}
                    onChange={(e) => setForm((f) => ({ ...f, longitude: e.target.value }))}
                  />
                </div>
                <div className="col-12 mb-3">
                  <PropertyMap
                    interactive
                    latitude={form.latitude}
                    longitude={form.longitude}
                    label="Set Property Coordinates"
                    height="220px"
                    onSelectCoordinates={(lat, lng) =>
                      setForm((f) => ({ ...f, latitude: lat, longitude: lng }))
                    }
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="description"
                    label="Description"
                    type="textarea"
                    rows={2}
                    value={form.description}
                    onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  />
                </div>
                <div className="col-md-6">
                  <FormField
                    name="house_rules_text"
                    label="House Rules (one per line)"
                    type="textarea"
                    rows={2}
                    value={form.house_rules_text}
                    onChange={(e) => setForm((f) => ({ ...f, house_rules_text: e.target.value }))}
                  />
                </div>
              </div>
              <div className="d-flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={submitting}>
                  {submitting ? "Saving..." : editingId ? "Save Changes" : "Create Property"}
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
        emptyTitle="No properties yet"
        emptyDescription="Create your first PG property to configure buildings, rooms, and beds."
        columns={[
          {
            key: "name",
            label: "Property",
            render: (r) => (
              <div>
                <div className="fw-semibold">{r.name}</div>
                <div className="small text-muted">
                  {r.city}, {r.state} - {r.pincode}
                </div>
              </div>
            ),
          },
          { key: "property_type", label: "Type" },
          {
            key: "beds",
            label: "Beds (Avail / Total)",
            render: (r) =>
              `${r.bed_counts?.available_beds ?? 0} / ${r.bed_counts?.total_beds ?? 0}`,
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex flex-wrap gap-1">
                {r.status !== "ARCHIVED" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-primary"
                    onClick={() => openEditForm(r)}
                  >
                    Edit
                  </button>
                ) : null}
                <button
                  type="button"
                  className="btn btn-sm btn-outline-secondary"
                  onClick={() => openImagesModal(r)}
                >
                  Images ({r.images?.length || 0})
                </button>
                {r.status === "DRAFT" ? (
                  <>
                    <button
                      type="button"
                      className="btn btn-sm btn-success"
                      onClick={() => handleStatusChange(r, "ACTIVE")}
                    >
                      Activate
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-outline-danger"
                      onClick={() =>
                        setConfirmState({ show: true, action: "delete", property: r })
                      }
                    >
                      Delete
                    </button>
                  </>
                ) : null}
                {r.status === "ACTIVE" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-warning"
                    onClick={() =>
                      setConfirmState({ show: true, action: "archive", property: r })
                    }
                  >
                    Archive
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      {selectedProperty ? (
        <div className="card pgc-stat-card mt-4">
          <div className="card-header bg-white d-flex justify-content-between align-items-center">
            <strong>Property Images: {selectedProperty.name}</strong>
            <button
              type="button"
              className="btn-close"
              aria-label="Close images panel"
              onClick={() => setSelectedProperty(null)}
            />
          </div>
          <div className="card-body">
            <form onSubmit={handleUploadImage} className="row g-2 align-items-end mb-3">
              <div className="col-md-5">
                <label htmlFor="prop-img-file" className="form-label small fw-medium">
                  Image File (JPG/PNG/WebP)
                </label>
                <input
                  id="prop-img-file"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="form-control form-control-sm"
                  onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                />
              </div>
              <div className="col-md-5">
                <FormField
                  name="caption"
                  label="Caption"
                  value={caption}
                  className="mb-0"
                  onChange={(e) => setCaption(e.target.value)}
                />
              </div>
              <div className="col-md-2">
                <button
                  type="submit"
                  className="btn btn-primary btn-sm w-100"
                  disabled={!uploadFile || uploading}
                >
                  {uploading ? "Uploading..." : "Upload"}
                </button>
              </div>
            </form>

            <div className="row g-2">
              {(selectedProperty.images || []).length === 0 ? (
                <p className="text-muted small mb-0">No images uploaded yet.</p>
              ) : (
                selectedProperty.images.map((img) => (
                  <div key={img.id} className="col-6 col-md-3">
                    <div className="border rounded p-2 bg-light">
                      <div className="small text-truncate mb-1">{img.caption || img.image_url}</div>
                      <button
                        type="button"
                        className="btn btn-outline-danger btn-sm w-100"
                        onClick={() => handleDeleteImage(img.id)}
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}

      <ConfirmModal
        show={confirmState.show}
        title={confirmState.action === "delete" ? "Delete Draft Property" : "Archive Property"}
        message={
          confirmState.action === "delete"
            ? `Permanently delete draft property "${confirmState.property?.name}"?`
            : `Archive "${confirmState.property?.name}"? Archived properties become read-only.`
        }
        confirmLabel={confirmState.action === "delete" ? "Delete" : "Archive"}
        confirmVariant="danger"
        onConfirm={() =>
          confirmState.action === "delete"
            ? handleDeleteProperty(confirmState.property)
            : handleStatusChange(confirmState.property, "ARCHIVED")
        }
        onCancel={() => setConfirmState({ show: false, action: null, property: null })}
      />
    </div>
  );
}
