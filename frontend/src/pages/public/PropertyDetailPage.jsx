import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { apiClient, unwrapData } from "../../api/client";
import LoadingSpinner from "../../components/LoadingSpinner";
import EnquiryForm from "../../components/EnquiryForm";
import PropertyDirections from "../../components/PropertyDirections";
import PublicLayout from "../../components/PublicLayout";
import WeeklyMenuGrid from "../../components/WeeklyMenuGrid";
import { extractApiError, formatDate, formatINR } from "../../utils/formatters";

const PG_TYPE_LABELS = {
  MENS: "Boys / Men's PG",
  WOMENS: "Girls / Women's PG",
  CO_LIVING: "Co-Living PG",
};

const FOOD_LABELS = {
  INCLUDED: "Included in Monthly Rent",
  OPTIONAL: "Optional Meal Plan",
  NOT_AVAILABLE: "No Meal Service Listed",
};

export default function PropertyDetailPage() {
  const { slug } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();

  const [moveInDate, setMoveInDate] = useState(searchParams.get("move_in_date") || "");
  const [endDate, setEndDate] = useState(searchParams.get("end_date") || "");

  const [detail, setDetail] = useState(null);
  const [foodMenu, setFoodMenu] = useState(null);
  const [selectedImgIdx, setSelectedImgIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDetail = useCallback(async () => {
    if (!slug) return;
    setLoading(true);
    setError("");
    try {
      const [detRes, menuRes] = await Promise.all([
        apiClient.get(`/public/properties/${slug}`, {
          params: {
            move_in_date: moveInDate || undefined,
            end_date: endDate || undefined,
          },
        }),
        apiClient.get(`/public/properties/${slug}/food-menu`).catch(() => null),
      ]);
      setDetail(unwrapData(detRes));
      setFoodMenu(menuRes ? unwrapData(menuRes) : null);
      setSelectedImgIdx(0);
    } catch (err) {
      setError(extractApiError(err, "Property listing not found").message);
      setDetail(null);
    } finally {
      setLoading(false);
    }
  }, [slug, moveInDate, endDate]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  function handleDateCheck(e) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (moveInDate) params.set("move_in_date", moveInDate);
    if (endDate) params.set("end_date", endDate);
    setSearchParams(params);
    loadDetail();
  }

  return (
    <PublicLayout>
      <div className="container py-4">
        <div className="mb-3 small">
          <Link to="/pgs" className="text-decoration-none text-secondary">
            Back to Explore PGs
          </Link>
        </div>

        {loading ? (
          <LoadingSpinner label="Loading property details..." />
        ) : error || !detail ? (
          <div className="card pgc-card p-5 text-center">
            <h1 className="h4 fw-bold mb-2">Listing Unavailable</h1>
            <p className="text-muted mb-3">
              {error || "This PG property is not currently published."}
            </p>
            <div>
              <Link to="/pgs" className="btn btn-primary btn-sm">
                Browse Available PGs
              </Link>
            </div>
          </div>
        ) : (
          <>
            {/* Header Summary */}
            <div className="mb-4">
              <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
                <span className="pgc-badge border text-dark bg-light">
                  {PG_TYPE_LABELS[detail.property_type] || detail.property_type}
                </span>
                <span
                  className={`pgc-badge ${
                    detail.available_beds > 0 ? "text-bg-success" : "text-bg-secondary"
                  }`}
                >
                  {detail.available_beds} of {detail.total_beds} beds available
                </span>
              </div>
              <h1 className="h2 fw-bold mb-1">{detail.name}</h1>
              <p className="text-secondary mb-1">
                {[detail.address_line1, detail.locality, detail.city, detail.state, detail.pincode]
                  .filter(Boolean)
                  .join(", ")}
              </p>
              {detail.tagline ? <p className="text-muted mb-0">{detail.tagline}</p> : null}
            </div>

            <div className="row g-4">
              {/* Main Content Column */}
              <div className="col-lg-8">
                {/* Gallery */}
                <div className="card pgc-card overflow-hidden mb-4">
                  {(detail.images || []).length > 0 ? (
                    <>
                      <img
                        src={detail.images[selectedImgIdx]?.image_url || detail.images[0].image_url}
                        alt={detail.images[selectedImgIdx]?.caption || detail.name}
                        className="w-100"
                        style={{ height: "360px", objectFit: "cover" }}
                      />
                      {detail.images.length > 1 ? (
                        <div className="p-2 d-flex flex-wrap gap-2 border-top bg-light">
                          {detail.images.map((img, idx) => (
                            <button
                              key={img.id}
                              type="button"
                              onClick={() => setSelectedImgIdx(idx)}
                              className={`p-0 border rounded overflow-hidden ${
                                idx === selectedImgIdx ? "border-warning border-2" : ""
                              }`}
                              style={{ width: "76px", height: "54px" }}
                              aria-label={`View photo ${idx + 1}`}
                            >
                              <img
                                src={img.image_url}
                                alt={img.caption || `${detail.name} thumbnail`}
                                className="w-100 h-100"
                                style={{ objectFit: "cover" }}
                              />
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </>
                  ) : (
                    <div
                      className="d-flex align-items-center justify-content-center text-muted small"
                      style={{ height: "260px", backgroundColor: "var(--pgc-bg-muted)" }}
                    >
                      No photographs uploaded by owner yet
                    </div>
                  )}
                </div>

                {/* About */}
                <div className="card pgc-card p-4 mb-4">
                  <h2 className="h5 fw-bold mb-2">About This Property</h2>
                  <p className="text-secondary mb-0">
                    {detail.description || "No detailed description provided by the property owner."}
                  </p>
                </div>

                {/* Room Sharing & Live Availability */}
                <div className="card pgc-card p-4 mb-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                    <div>
                      <h2 className="h5 fw-bold mb-1">Room Sharing & Live Bed Availability</h2>
                      <p className="small text-muted mb-0">
                        Showing live bed counts for move-in on{" "}
                        <strong>{formatDate(detail.query_move_in_date)}</strong>
                        {detail.query_end_date ? ` through ${formatDate(detail.query_end_date)}` : ""}.
                      </p>
                    </div>
                  </div>

                  <form onSubmit={handleDateCheck} className="row g-2 align-items-end mb-3">
                    <div className="col-sm-4">
                      <label htmlFor="d-move-in" className="form-label small fw-medium mb-1">
                        Check Move-in Date
                      </label>
                      <input
                        id="d-move-in"
                        type="date"
                        className="form-control form-control-sm"
                        value={moveInDate}
                        onChange={(e) => setMoveInDate(e.target.value)}
                      />
                    </div>
                    <div className="col-sm-4">
                      <label htmlFor="d-end-date" className="form-label small fw-medium mb-1">
                        Check-out Date (optional)
                      </label>
                      <input
                        id="d-end-date"
                        type="date"
                        className="form-control form-control-sm"
                        value={endDate}
                        onChange={(e) => setEndDate(e.target.value)}
                      />
                    </div>
                    <div className="col-sm-4">
                      <button type="submit" className="btn btn-outline-primary btn-sm w-100">
                        Update Availability
                      </button>
                    </div>
                  </form>

                  {(detail.sharing_options || []).length === 0 ? (
                    <p className="text-muted small mb-0">No active rooms configured yet.</p>
                  ) : (
                    <div className="table-responsive">
                      <table className="table table-sm align-middle mb-0">
                        <thead className="table-light">
                          <tr>
                            <th>Sharing Type</th>
                            <th>Rooms</th>
                            <th>Monthly Rent</th>
                            <th>Security Deposit</th>
                            <th>Available Beds</th>
                          </tr>
                        </thead>
                        <tbody>
                          {detail.sharing_options.map((opt) => (
                            <tr key={opt.room_type}>
                              <td className="fw-semibold">{opt.room_type}</td>
                              <td>{opt.room_count}</td>
                              <td className="tabular-nums">
                                {opt.min_monthly_rent === opt.max_monthly_rent
                                  ? formatINR(opt.min_monthly_rent)
                                  : `${formatINR(opt.min_monthly_rent)} - ${formatINR(
                                      opt.max_monthly_rent
                                    )}`}
                              </td>
                              <td className="tabular-nums">
                                {opt.min_security_deposit !== null
                                  ? formatINR(opt.min_security_deposit)
                                  : "-"}
                              </td>
                              <td>
                                <span
                                  className={`pgc-badge ${
                                    opt.available_beds > 0 ? "text-bg-success" : "text-bg-secondary"
                                  }`}
                                >
                                  {opt.available_beds} / {opt.total_beds} free
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                {/* Amenities */}
                <div className="card pgc-card p-4 mb-4">
                  <h2 className="h5 fw-bold mb-3">Facilities & Amenities</h2>
                  {(detail.amenities || []).length === 0 ? (
                    <p className="text-muted small mb-0">No structured amenities listed yet.</p>
                  ) : (
                    <div className="d-flex flex-wrap gap-2">
                      {detail.amenities.map((am) => (
                        <span key={am.id} className="pgc-badge border bg-light text-dark">
                          {am.label}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {/* Food Summary & Weekly Menu */}
                <div className="card pgc-card p-4 mb-4">
                  <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
                    <h2 className="h5 fw-bold mb-0">Food Service & Weekly Menu</h2>
                    <Link to={`/pgs/${detail.slug}/food-menu`} className="btn btn-outline-primary btn-sm">
                      Open Weekly Menu
                    </Link>
                  </div>
                  <p className="mb-1 fw-semibold">
                    {FOOD_LABELS[detail.food_availability] || detail.food_availability}
                  </p>
                  {detail.food_availability === "OPTIONAL" && Number(detail.food_monthly_charge) > 0 ? (
                    <p className="text-secondary small mb-3">
                      Additional meal charge: {formatINR(detail.food_monthly_charge)} / month
                    </p>
                  ) : null}
                  {foodMenu?.notes ? (
                    <p className="text-muted small mb-3">{foodMenu.notes}</p>
                  ) : null}
                  <WeeklyMenuGrid items={foodMenu?.is_published ? foodMenu.items : []} />
                </div>

                <div className="card pgc-card p-4 mb-4">
                  <h2 className="h5 fw-bold mb-2">House Rules</h2>
                  {(detail.house_rules || []).length === 0 ? (
                    <p className="text-muted small mb-0">No special house rules specified.</p>
                  ) : (
                    <ul className="mb-0 ps-3 text-secondary">
                      {detail.house_rules.map((rule, idx) => (
                        <li key={idx}>{rule}</li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Map & Directions */}
                <PropertyDirections
                  name={detail.name}
                  latitude={detail.latitude}
                  longitude={detail.longitude}
                  fullAddress={[
                    detail.address_line1,
                    detail.address_line2,
                    detail.locality,
                    detail.city,
                    detail.state,
                    detail.pincode,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                />
              </div>

              {/* Right Column Summary */}
              <div className="col-lg-4">
                <div className="card pgc-card p-4 sticky-top" style={{ top: "84px" }}>
                  <div className="pgc-stat-label mb-1">Starting Monthly Rent</div>
                  <div className="h3 fw-bold tabular-nums mb-3">
                    {detail.min_monthly_rent !== null
                      ? `${formatINR(detail.min_monthly_rent)} / mo`
                      : "Contact Owner"}
                  </div>

                  <div className="border-top border-bottom py-3 my-2 small d-flex flex-column gap-2">
                    <div className="d-flex justify-content-between">
                      <span className="text-muted">Available Beds</span>
                      <strong>
                        {detail.available_beds} / {detail.total_beds}
                      </strong>
                    </div>
                    <div className="d-flex justify-content-between">
                      <span className="text-muted">Food Plan</span>
                      <strong>
                        {detail.food_availability === "INCLUDED"
                          ? "Included"
                          : detail.food_availability === "OPTIONAL"
                          ? `Optional (${formatINR(detail.food_monthly_charge)})`
                          : "Not Available"}
                      </strong>
                    </div>
                    <div className="d-flex justify-content-between">
                      <span className="text-muted">City</span>
                      <strong>{detail.city}</strong>
                    </div>
                  </div>

                  <div className="mt-3">
                    <EnquiryForm
                      slug={detail.slug}
                      propertyName={detail.name}
                      defaultMoveInDate={moveInDate}
                      sharingOptions={detail.sharing_options}
                    />
                    <div className="mt-2 text-center small">
                      <Link to={`/pgs/${detail.slug}/enquire`} className="text-decoration-none">
                        Open Standalone Enquiry Page
                      </Link>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </PublicLayout>
  );
}
