import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { apiClient, unwrapEnvelope } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import PropertyCard from "../../components/PropertyCard";
import PropertyMap from "../../components/PropertyMap";
import PublicLayout from "../../components/PublicLayout";
import SkeletonCard from "../../components/SkeletonCard";
import { extractApiError } from "../../utils/formatters";

const AMENITY_OPTIONS = [
  { code: "WIFI", label: "Wi-Fi" },
  { code: "LAUNDRY", label: "Laundry" },
  { code: "CCTV", label: "CCTV Security" },
  { code: "POWER_BACKUP", label: "Power Backup" },
  { code: "AC", label: "Air Conditioning" },
  { code: "PARKING", label: "Parking" },
];

export default function ExplorePGsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [filters, setFilters] = useState({
    q: searchParams.get("q") || "",
    city: searchParams.get("city") || "",
    locality: searchParams.get("locality") || "",
    pg_type: searchParams.get("pg_type") || "",
    room_type: searchParams.get("room_type") || "",
    min_rent: searchParams.get("min_rent") || "",
    max_rent: searchParams.get("max_rent") || "",
    food_availability: searchParams.get("food_availability") || "",
    move_in_date: searchParams.get("move_in_date") || "",
    amenities: searchParams.get("amenities")
      ? searchParams.get("amenities").split(",").filter(Boolean)
      : [],
  });

  const [page, setPage] = useState(Number(searchParams.get("page") || 1));
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showMobileFilters, setShowMobileFilters] = useState(false);
  const [viewMode, setViewMode] = useState("list");

  const loadListings = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/public/properties", {
        params: {
          page,
          page_size: 9,
          q: filters.q.trim() || undefined,
          city: filters.city.trim() || undefined,
          locality: filters.locality.trim() || undefined,
          pg_type: filters.pg_type || undefined,
          room_type: filters.room_type || undefined,
          min_rent: filters.min_rent || undefined,
          max_rent: filters.max_rent || undefined,
          food_availability: filters.food_availability || undefined,
          move_in_date: filters.move_in_date || undefined,
          amenities: filters.amenities.length > 0 ? filters.amenities.join(",") : undefined,
        },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to search PG properties").message);
    } finally {
      setLoading(false);
    }
  }, [page, filters]);

  useEffect(() => {
    loadListings();
  }, [loadListings]);

  function applyFiltersToUrl(nextFilters, nextPage = 1) {
    const params = new URLSearchParams();
    for (const key of [
      "q",
      "city",
      "locality",
      "pg_type",
      "room_type",
      "min_rent",
      "max_rent",
      "food_availability",
      "move_in_date",
    ]) {
      const val = String(nextFilters[key] || "").trim();
      if (val) params.set(key, val);
    }
    if (nextFilters.amenities.length > 0) {
      params.set("amenities", nextFilters.amenities.join(","));
    }
    if (nextPage > 1) params.set("page", String(nextPage));
    setSearchParams(params);
  }

  function handleSearchSubmit(e) {
    e.preventDefault();
    setPage(1);
    applyFiltersToUrl(filters, 1);
  }

  function toggleAmenity(code) {
    const nextAmenities = filters.amenities.includes(code)
      ? filters.amenities.filter((c) => c !== code)
      : [...filters.amenities, code];
    const next = { ...filters, amenities: nextAmenities };
    setFilters(next);
    setPage(1);
    applyFiltersToUrl(next, 1);
  }

  function clearFilters() {
    const empty = {
      q: "",
      city: "",
      locality: "",
      pg_type: "",
      room_type: "",
      min_rent: "",
      max_rent: "",
      food_availability: "",
      move_in_date: "",
      amenities: [],
    };
    setFilters(empty);
    setPage(1);
    setSearchParams(new URLSearchParams());
  }

  const moveInQS = filters.move_in_date ? `move_in_date=${filters.move_in_date}` : "";

  return (
    <PublicLayout>
      <div className="container py-4">
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-4">
          <div>
            <h1 className="h3 fw-bold mb-1">Explore PG Properties</h1>
            <p className="text-muted small mb-0">
              Filter by location, rent budget, PG type, sharing option, and move-in date.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-outline-secondary btn-sm d-lg-none"
            onClick={() => setShowMobileFilters((v) => !v)}
          >
            {showMobileFilters ? "Hide Filters" : "Show Filters"}
          </button>
        </div>

        <div className="row g-4">
          {/* Filter Sidebar */}
          <aside className={`col-lg-3 ${showMobileFilters ? "" : "d-none d-lg-block"}`}>
            <form
              onSubmit={handleSearchSubmit}
              className="card pgc-card p-3"
              aria-label="Filter PG search results"
            >
              <div className="d-flex justify-content-between align-items-center mb-3">
                <strong className="small text-uppercase">Filters</strong>
                <button
                  type="button"
                  className="btn btn-link btn-sm p-0 text-decoration-none"
                  onClick={clearFilters}
                >
                  Reset
                </button>
              </div>

              <div className="mb-3">
                <label htmlFor="f-q" className="form-label small fw-medium">
                  Keyword
                </label>
                <input
                  id="f-q"
                  type="text"
                  className="form-control form-control-sm"
                  placeholder="PG name or street"
                  value={filters.q}
                  onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))}
                />
              </div>

              <div className="mb-3">
                <label htmlFor="f-city" className="form-label small fw-medium">
                  City
                </label>
                <input
                  id="f-city"
                  type="text"
                  className="form-control form-control-sm"
                  placeholder="e.g. Bengaluru"
                  value={filters.city}
                  onChange={(e) => setFilters((f) => ({ ...f, city: e.target.value }))}
                />
              </div>

              <div className="mb-3">
                <label htmlFor="f-locality" className="form-label small fw-medium">
                  Locality
                </label>
                <input
                  id="f-locality"
                  type="text"
                  className="form-control form-control-sm"
                  placeholder="e.g. Koramangala"
                  value={filters.locality}
                  onChange={(e) => setFilters((f) => ({ ...f, locality: e.target.value }))}
                />
              </div>

              <div className="mb-3">
                <label htmlFor="f-move-in" className="form-label small fw-medium">
                  Move-in Date
                </label>
                <input
                  id="f-move-in"
                  type="date"
                  className="form-control form-control-sm"
                  value={filters.move_in_date}
                  onChange={(e) => setFilters((f) => ({ ...f, move_in_date: e.target.value }))}
                />
              </div>

              <div className="mb-3">
                <label htmlFor="f-pg-type" className="form-label small fw-medium">
                  PG Type
                </label>
                <select
                  id="f-pg-type"
                  className="form-select form-select-sm"
                  value={filters.pg_type}
                  onChange={(e) => setFilters((f) => ({ ...f, pg_type: e.target.value }))}
                >
                  <option value="">All Types</option>
                  <option value="MENS">Boys / Men's PG</option>
                  <option value="WOMENS">Girls / Women's PG</option>
                  <option value="CO_LIVING">Co-Living</option>
                </select>
              </div>

              <div className="mb-3">
                <label htmlFor="f-room-type" className="form-label small fw-medium">
                  Room Sharing
                </label>
                <select
                  id="f-room-type"
                  className="form-select form-select-sm"
                  value={filters.room_type}
                  onChange={(e) => setFilters((f) => ({ ...f, room_type: e.target.value }))}
                >
                  <option value="">Any Sharing</option>
                  <option value="SINGLE">Single</option>
                  <option value="DOUBLE">Double</option>
                  <option value="TRIPLE">Triple</option>
                  <option value="SHARED">Shared</option>
                </select>
              </div>

              <div className="row g-2 mb-3">
                <div className="col-6">
                  <label htmlFor="f-min-rent" className="form-label small fw-medium">
                    Min Rent
                  </label>
                  <input
                    id="f-min-rent"
                    type="number"
                    min="0"
                    className="form-control form-control-sm"
                    value={filters.min_rent}
                    onChange={(e) => setFilters((f) => ({ ...f, min_rent: e.target.value }))}
                  />
                </div>
                <div className="col-6">
                  <label htmlFor="f-max-rent" className="form-label small fw-medium">
                    Max Rent
                  </label>
                  <input
                    id="f-max-rent"
                    type="number"
                    min="0"
                    className="form-control form-control-sm"
                    value={filters.max_rent}
                    onChange={(e) => setFilters((f) => ({ ...f, max_rent: e.target.value }))}
                  />
                </div>
              </div>

              <div className="mb-3">
                <label htmlFor="f-food" className="form-label small fw-medium">
                  Food Availability
                </label>
                <select
                  id="f-food"
                  className="form-select form-select-sm"
                  value={filters.food_availability}
                  onChange={(e) =>
                    setFilters((f) => ({ ...f, food_availability: e.target.value }))
                  }
                >
                  <option value="">Any</option>
                  <option value="INCLUDED">Included in Rent</option>
                  <option value="OPTIONAL">Optional Extra</option>
                  <option value="NOT_AVAILABLE">No Meal Plan</option>
                </select>
              </div>

              <div className="mb-3">
                <div className="form-label small fw-medium">Amenities</div>
                {AMENITY_OPTIONS.map((am) => (
                  <div key={am.code} className="form-check">
                    <input
                      id={`am-${am.code}`}
                      type="checkbox"
                      className="form-check-input"
                      checked={filters.amenities.includes(am.code)}
                      onChange={() => toggleAmenity(am.code)}
                    />
                    <label htmlFor={`am-${am.code}`} className="form-check-label small">
                      {am.label}
                    </label>
                  </div>
                ))}
              </div>

              <button type="submit" className="btn btn-primary btn-sm w-100">
                Apply Filters
              </button>
            </form>
          </aside>

          {/* Search Results */}
          <div className="col-lg-9">
            {error ? <div className="alert alert-danger">{error}</div> : null}

            {!loading && meta ? (
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3 small text-muted">
                <div>
                  <span>{meta.total_items} matching PG property(ies)</span>
                  {filters.move_in_date ? (
                    <span className="ms-2">
                      (Availability for move-in on {filters.move_in_date})
                    </span>
                  ) : null}
                </div>
                <div className="btn-group btn-group-sm" role="group" aria-label="Results view mode">
                  <button
                    type="button"
                    className={`btn ${viewMode === "list" ? "btn-primary" : "btn-outline-secondary"}`}
                    onClick={() => setViewMode("list")}
                  >
                    List View
                  </button>
                  <button
                    type="button"
                    className={`btn ${viewMode === "map" ? "btn-primary" : "btn-outline-secondary"}`}
                    onClick={() => setViewMode("map")}
                  >
                    Map View
                  </button>
                </div>
              </div>
            ) : null}

            {loading ? (
              <div className="row g-4">
                {[1, 2, 3, 4, 5, 6].map((idx) => (
                  <div key={idx} className="col-md-6 col-xl-4">
                    <SkeletonCard showImage lines={3} />
                  </div>
                ))}
              </div>
            ) : rows.length === 0 ? (
              <EmptyState
                title="No PG listings match your search"
                description="Try clearing some filters or selecting a different city or budget range."
                action={
                  <button type="button" className="btn btn-outline-primary btn-sm" onClick={clearFilters}>
                    Clear All Filters
                  </button>
                }
              />
            ) : viewMode === "map" ? (
              <div className="card pgc-card p-3 mb-4">
                {rows.some((p) => p.latitude !== null && p.longitude !== null) ? (
                  <>
                    <PropertyMap
                      markers={rows}
                      label="Matching PG Locations"
                      height="440px"
                    />
                    <p className="small text-muted mt-2 mb-0">
                      Click any pin to view live bed availability and full details.
                    </p>
                  </>
                ) : (
                  <EmptyState
                    title="No map coordinates on these listings"
                    description="Switch back to List View to inspect these properties, as their owners have not pinned coordinates yet."
                    action={
                      <button
                        type="button"
                        className="btn btn-outline-primary btn-sm"
                        onClick={() => setViewMode("list")}
                      >
                        Back to List View
                      </button>
                    }
                  />
                )}
              </div>
            ) : (
              <>
                <div className="row g-4">
                  {rows.map((prop) => (
                    <div key={prop.id} className="col-md-6 col-xl-4">
                      <PropertyCard property={prop} queryString={moveInQS} />
                    </div>
                  ))}
                </div>

                {meta && meta.total_pages > 1 ? (
                  <div className="d-flex justify-content-between align-items-center mt-4 pt-3 border-top">
                    <small className="text-muted">
                      Page {meta.page} of {meta.total_pages}
                    </small>
                    <div className="btn-group btn-group-sm">
                      <button
                        type="button"
                        className="btn btn-outline-secondary"
                        disabled={page <= 1}
                        onClick={() => {
                          const nextPage = page - 1;
                          setPage(nextPage);
                          applyFiltersToUrl(filters, nextPage);
                        }}
                      >
                        Previous
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline-secondary"
                        disabled={page >= meta.total_pages}
                        onClick={() => {
                          const nextPage = page + 1;
                          setPage(nextPage);
                          applyFiltersToUrl(filters, nextPage);
                        }}
                      >
                        Next
                      </button>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </div>
        </div>
      </div>
    </PublicLayout>
  );
}
