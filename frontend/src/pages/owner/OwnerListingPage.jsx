import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime } from "../../utils/formatters";

const STANDARD_AMENITIES = [
  { code: "WIFI", label: "High-Speed Wi-Fi", category: "CONNECTIVITY" },
  { code: "LAUNDRY", label: "Washing Machine / Laundry", category: "GENERAL" },
  { code: "CCTV", label: "24/7 CCTV Surveillance", category: "SECURITY" },
  { code: "POWER_BACKUP", label: "Power Backup", category: "GENERAL" },
  { code: "AC", label: "Air Conditioning", category: "ROOM" },
  { code: "PARKING", label: "Two-Wheeler Parking", category: "GENERAL" },
  { code: "BIOMETRIC", label: "Biometric Entry", category: "SECURITY" },
  { code: "DINING_HALL", label: "Common Dining Area", category: "DINING" },
];

export default function OwnerListingPage() {
  const { showSuccess, showError } = useToast();
  const [properties, setProperties] = useState([]);
  const [propertyId, setPropertyId] = useState("");
  const [listing, setListing] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    tagline: "",
    locality: "",
    food_availability: "NOT_AVAILABLE",
    food_monthly_charge: "0.00",
  });
  const [selectedAmenities, setSelectedAmenities] = useState([]);
  const [customAmenity, setCustomAmenity] = useState({
    code: "",
    label: "",
    category: "GENERAL",
  });
  const [confirmUnpublish, setConfirmUnpublish] = useState(false);

  useEffect(() => {
    apiClient
      .get("/properties", { params: { page: 1, page_size: 100 } })
      .then((res) => {
        const list = unwrapData(res) || [];
        setProperties(list);
        if (list.length > 0) setPropertyId(list[0].id);
      })
      .catch((err) => showError(extractApiError(err, "Failed to load properties").message))
      .finally(() => setLoading(false));
  }, [showError]);

  const loadListing = useCallback(async () => {
    if (!propertyId) return;
    setLoading(true);
    try {
      const res = await apiClient.get(`/properties/${propertyId}/listing`);
      const data = unwrapData(res);
      setListing(data);
      setForm({
        tagline: data.tagline || "",
        locality: data.locality || "",
        food_availability: data.food_availability || "NOT_AVAILABLE",
        food_monthly_charge: String(data.food_monthly_charge ?? "0.00"),
      });
      setSelectedAmenities(
        (data.amenities || []).map((a) => ({
          code: a.code,
          label: a.label,
          category: a.category,
        }))
      );
    } catch (err) {
      showError(extractApiError(err, "Failed to load listing configuration").message);
    } finally {
      setLoading(false);
    }
  }, [propertyId, showError]);

  useEffect(() => {
    loadListing();
  }, [loadListing]);

  function toggleStandardAmenity(item) {
    setSelectedAmenities((prev) => {
      const exists = prev.some((a) => a.code === item.code);
      if (exists) return prev.filter((a) => a.code !== item.code);
      return [...prev, item];
    });
  }

  function handleAddCustomAmenity() {
    const code = customAmenity.code.trim().toUpperCase().replace(/[^A-Z0-9_-]/g, "_");
    const label = customAmenity.label.trim();
    if (!code || !label) return;
    if (selectedAmenities.some((a) => a.code === code)) {
      showError("Amenity code already added");
      return;
    }
    setSelectedAmenities((prev) => [...prev, { code, label, category: customAmenity.category }]);
    setCustomAmenity({ code: "", label: "", category: "GENERAL" });
  }

  async function handleSave(e) {
    e.preventDefault();
    if (!propertyId) return;
    setSaving(true);
    try {
      const res = await apiClient.put(`/properties/${propertyId}/listing`, {
        tagline: form.tagline.trim() || null,
        locality: form.locality.trim() || null,
        food_availability: form.food_availability,
        food_monthly_charge: form.food_monthly_charge || "0.00",
        amenities: selectedAmenities,
      });
      setListing(unwrapData(res));
      showSuccess("Public listing details saved");
    } catch (err) {
      showError(extractApiError(err, "Failed to save listing").message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePublishChange(isPublished) {
    if (!propertyId) return;
    setSaving(true);
    try {
      const res = await apiClient.patch(`/properties/${propertyId}/listing/publish`, {
        is_published: isPublished,
      });
      setListing(unwrapData(res));
      setConfirmUnpublish(false);
      showSuccess(isPublished ? "Property published on PG Connect" : "Property unpublished");
    } catch (err) {
      showError(extractApiError(err, "Unable to change publish state").message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Public Listing & Amenities</h1>
        <select
          aria-label="Select Property"
          className="form-select form-select-sm w-auto"
          value={propertyId}
          onChange={(e) => setPropertyId(e.target.value)}
        >
          {properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.status})
            </option>
          ))}
        </select>
      </div>

      {!propertyId ? (
        <div className="alert alert-info">Create a PG property first to configure a public listing.</div>
      ) : loading ? (
        <LoadingSpinner />
      ) : listing ? (
        <>
          {/* Publish Banner */}
          <div className="card pgc-stat-card mb-4">
            <div className="card-body d-flex flex-wrap justify-content-between align-items-center gap-3">
              <div>
                <div className="d-flex align-items-center gap-2 mb-1">
                  <strong>{listing.property_name}</strong>
                  <StatusBadge status={listing.property_status} />
                  <StatusBadge status={listing.is_published ? "ACTIVE" : "DRAFT"} />
                </div>
                <div className="small text-muted">
                  {listing.is_published
                    ? `Published at ${formatDateTime(listing.published_at)}`
                    : "Not visible to public search visitors yet. Property must be ACTIVE with at least 1 available/bookable bed."}
                </div>
              </div>

              <div className="d-flex gap-2">
                {listing.is_published ? (
                  <button
                    type="button"
                    className="btn btn-outline-danger btn-sm"
                    disabled={saving}
                    onClick={() => setConfirmUnpublish(true)}
                  >
                    Unpublish Listing
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={saving}
                    onClick={() => handlePublishChange(true)}
                  >
                    Publish Listing
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Listing Details Form */}
          <div className="card pgc-stat-card">
            <div className="card-header bg-white fw-semibold">Public Marketplace Information</div>
            <div className="card-body">
              <form onSubmit={handleSave}>
                <div className="row">
                  <div className="col-md-6">
                    <FormField
                      name="locality"
                      label="Locality / Neighborhood"
                      placeholder="e.g. Koramangala 4th Block"
                      value={form.locality}
                      onChange={(e) => setForm((f) => ({ ...f, locality: e.target.value }))}
                    />
                  </div>
                  <div className="col-md-6">
                    <FormField
                      name="tagline"
                      label="Short Listing Tagline"
                      placeholder="e.g. Quiet single and twin-sharing rooms near metro"
                      value={form.tagline}
                      onChange={(e) => setForm((f) => ({ ...f, tagline: e.target.value }))}
                    />
                  </div>
                  <div className="col-md-6">
                    <FormField
                      name="food_availability"
                      label="Food Availability"
                      type="select"
                      value={form.food_availability}
                      options={[
                        { value: "NOT_AVAILABLE", label: "No Meal Service" },
                        { value: "INCLUDED", label: "Included in Monthly Rent" },
                        { value: "OPTIONAL", label: "Optional (Extra Charge)" },
                      ]}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, food_availability: e.target.value }))
                      }
                    />
                  </div>
                  <div className="col-md-6">
                    <FormField
                      name="food_monthly_charge"
                      label="Monthly Food Charge (INR)"
                      type="number"
                      min="0"
                      step="0.01"
                      disabled={form.food_availability !== "OPTIONAL"}
                      value={form.food_monthly_charge}
                      onChange={(e) =>
                        setForm((f) => ({ ...f, food_monthly_charge: e.target.value }))
                      }
                    />
                  </div>
                </div>

                <hr />

                <h2 className="h6 fw-semibold mb-2">Facilities & Amenities</h2>
                <div className="row g-2 mb-3">
                  {STANDARD_AMENITIES.map((am) => {
                    const checked = selectedAmenities.some((s) => s.code === am.code);
                    return (
                      <div key={am.code} className="col-6 col-md-3">
                        <div className="form-check">
                          <input
                            id={`own-am-${am.code}`}
                            type="checkbox"
                            className="form-check-input"
                            checked={checked}
                            onChange={() => toggleStandardAmenity(am)}
                          />
                          <label htmlFor={`own-am-${am.code}`} className="form-check-label small">
                            {am.label}
                          </label>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="row g-2 align-items-end mb-4 p-2 border rounded bg-light">
                  <div className="col-md-3">
                    <FormField
                      name="cust_code"
                      label="Custom Code"
                      placeholder="e.g. GYM"
                      className="mb-0"
                      value={customAmenity.code}
                      onChange={(e) =>
                        setCustomAmenity((c) => ({ ...c, code: e.target.value }))
                      }
                    />
                  </div>
                  <div className="col-md-4">
                    <FormField
                      name="cust_label"
                      label="Label"
                      placeholder="e.g. Fitness Room"
                      className="mb-0"
                      value={customAmenity.label}
                      onChange={(e) =>
                        setCustomAmenity((c) => ({ ...c, label: e.target.value }))
                      }
                    />
                  </div>
                  <div className="col-md-3">
                    <FormField
                      name="cust_cat"
                      label="Category"
                      type="select"
                      className="mb-0"
                      value={customAmenity.category}
                      options={[
                        { value: "GENERAL", label: "General" },
                        { value: "ROOM", label: "Room" },
                        { value: "SECURITY", label: "Security" },
                        { value: "DINING", label: "Dining" },
                        { value: "CONNECTIVITY", label: "Connectivity" },
                        { value: "OTHER", label: "Other" },
                      ]}
                      onChange={(e) =>
                        setCustomAmenity((c) => ({ ...c, category: e.target.value }))
                      }
                    />
                  </div>
                  <div className="col-md-2">
                    <button
                      type="button"
                      className="btn btn-outline-secondary btn-sm w-100"
                      onClick={handleAddCustomAmenity}
                    >
                      Add Item
                    </button>
                  </div>
                </div>

                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? "Saving..." : "Save Listing Details"}
                </button>
              </form>
            </div>
          </div>
        </>
      ) : null}

      <ConfirmModal
        show={confirmUnpublish}
        title="Unpublish Public Listing"
        message={`Remove "${listing?.property_name}" from public PG Connect search results? Existing stays and invoices will not be affected.`}
        confirmLabel="Unpublish"
        confirmVariant="danger"
        submitting={saving}
        onConfirm={() => handlePublishChange(false)}
        onCancel={() => setConfirmUnpublish(false)}
      />
    </div>
  );
}
