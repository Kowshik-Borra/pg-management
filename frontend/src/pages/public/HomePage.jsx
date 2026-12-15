import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient, unwrapData } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import PropertyCard from "../../components/PropertyCard";
import PublicLayout from "../../components/PublicLayout";
import SkeletonCard from "../../components/SkeletonCard";
import { extractApiError } from "../../utils/formatters";

export default function HomePage() {
  const navigate = useNavigate();

  const [searchForm, setSearchForm] = useState({
    q: "",
    move_in_date: "",
    max_rent: "",
    pg_type: "",
  });

  const [featured, setFeatured] = useState([]);
  const [recent, setRecent] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    Promise.all([
      apiClient.get("/public/properties/featured", { params: { limit: 6 } }),
      apiClient.get("/public/properties/recent", { params: { limit: 6 } }),
    ])
      .then(([featRes, recRes]) => {
        if (!active) return;
        setFeatured(unwrapData(featRes) || []);
        setRecent(unwrapData(recRes) || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Unable to load published listings").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function handleSearchSubmit(e) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (searchForm.q.trim()) params.set("q", searchForm.q.trim());
    if (searchForm.move_in_date) params.set("move_in_date", searchForm.move_in_date);
    if (searchForm.max_rent) params.set("max_rent", searchForm.max_rent);
    if (searchForm.pg_type) params.set("pg_type", searchForm.pg_type);
    const qs = params.toString();
    navigate(qs ? `/pgs?${qs}` : "/pgs");
  }

  return (
    <PublicLayout>
      {/* Hero + Search */}
      <section className="py-5 border-bottom bg-white">
        <div className="container">
          <div className="row justify-content-center">
            <div className="col-lg-10">
              <div className="mb-4">
                <span className="pgc-badge border text-dark bg-light mb-3">
                  Verified Bed Inventory
                </span>
                <h1 className="display-6 fw-bold text-dark mb-3">
                  Find Paying Guest Accommodation With Real Bed Availability
                </h1>
                <p className="text-secondary fs-6 mb-0" style={{ maxWidth: "680px" }}>
                  Compare rooms, monthly rent, deposits, amenities, and weekly meal schedules from
                  verified PG operators before sending a booking enquiry.
                </p>
              </div>

              <form
                onSubmit={handleSearchSubmit}
                className="card pgc-card p-3 p-md-4"
                style={{ backgroundColor: "var(--pgc-bg-surface)" }}
                aria-label="Search PG properties"
              >
                <div className="row g-3 align-items-end">
                  <div className="col-12 col-md-4">
                    <label htmlFor="home-location" className="form-label small fw-semibold">
                      City or Locality
                    </label>
                    <input
                      id="home-location"
                      type="text"
                      className="form-control"
                      placeholder="e.g. Bengaluru, Koramangala"
                      value={searchForm.q}
                      onChange={(e) => setSearchForm((f) => ({ ...f, q: e.target.value }))}
                    />
                  </div>
                  <div className="col-6 col-md-2">
                    <label htmlFor="home-move-in" className="form-label small fw-semibold">
                      Move-in Date
                    </label>
                    <input
                      id="home-move-in"
                      type="date"
                      className="form-control"
                      value={searchForm.move_in_date}
                      onChange={(e) =>
                        setSearchForm((f) => ({ ...f, move_in_date: e.target.value }))
                      }
                    />
                  </div>
                  <div className="col-6 col-md-2">
                    <label htmlFor="home-budget" className="form-label small fw-semibold">
                      Max Budget (INR)
                    </label>
                    <input
                      id="home-budget"
                      type="number"
                      min="0"
                      step="500"
                      className="form-control"
                      placeholder="e.g. 12000"
                      value={searchForm.max_rent}
                      onChange={(e) => setSearchForm((f) => ({ ...f, max_rent: e.target.value }))}
                    />
                  </div>
                  <div className="col-12 col-md-2">
                    <label htmlFor="home-pg-type" className="form-label small fw-semibold">
                      PG Type
                    </label>
                    <select
                      id="home-pg-type"
                      className="form-select"
                      value={searchForm.pg_type}
                      onChange={(e) => setSearchForm((f) => ({ ...f, pg_type: e.target.value }))}
                    >
                      <option value="">All Types</option>
                      <option value="MENS">Boys / Men's</option>
                      <option value="WOMENS">Girls / Women's</option>
                      <option value="CO_LIVING">Co-Living</option>
                    </select>
                  </div>
                  <div className="col-12 col-md-2">
                    <button type="submit" className="btn btn-primary w-100">
                      Search PGs
                    </button>
                  </div>
                </div>
              </form>
            </div>
          </div>
        </div>
      </section>

      {/* Featured Published Listings */}
      <section className="py-5">
        <div className="container">
          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-4">
            <div>
              <h2 className="h4 fw-bold mb-1">Featured PG Properties</h2>
              <p className="text-muted small mb-0">
                Listings currently published by approved PG operators.
              </p>
            </div>
            <Link to="/pgs" className="btn btn-outline-primary btn-sm">
              Explore All PGs
            </Link>
          </div>

          {error ? <div className="alert alert-danger">{error}</div> : null}

          {loading ? (
            <div className="row g-4">
              {[1, 2, 3].map((idx) => (
                <div key={idx} className="col-md-6 col-lg-4">
                  <SkeletonCard showImage lines={3} />
                </div>
              ))}
            </div>
          ) : featured.length === 0 ? (
            <EmptyState
              title="No published PG listings yet"
              description="Properties appear here once an approved PG owner activates beds and publishes a listing."
              action={
                <Link to="/register?role=owner" className="btn btn-primary btn-sm">
                  Register as a PG Owner
                </Link>
              }
            />
          ) : (
            <div className="row g-4">
              {featured.map((prop) => (
                <div key={prop.id} className="col-md-6 col-lg-4">
                  <PropertyCard property={prop} />
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Recently Added Listings (only rendered when real published listings exist) */}
      {!loading && recent.length > 0 ? (
        <section className="py-5 pgc-surface">
          <div className="container">
            <div className="d-flex justify-content-between align-items-center mb-4">
              <h2 className="h4 fw-bold mb-0">Recently Published</h2>
              <Link to="/pgs" className="text-decoration-none small fw-semibold">
                View all listings
              </Link>
            </div>
            <div className="row g-4">
              {recent.map((prop) => (
                <div key={prop.id} className="col-md-6 col-lg-4">
                  <PropertyCard property={prop} />
                </div>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      {/* How Request-Based Booking Works */}
      <section className="py-5">
        <div className="container">
          <h2 className="h4 fw-bold mb-4">How PG Connect Works</h2>
          <div className="row g-4">
            <div className="col-md-4">
              <div className="card pgc-card h-100 p-4">
                <div className="pgc-stat-label mb-2">Step 1</div>
                <h3 className="h6 fw-bold mb-2">Check Live Bed Availability</h3>
                <p className="text-secondary small mb-0">
                  Every listing reflects real room sharing types and date-aware bed counts derived
                  directly from reservations and active stays.
                </p>
              </div>
            </div>
            <div className="col-md-4">
              <div className="card pgc-card h-100 p-4">
                <div className="pgc-stat-label mb-2">Step 2</div>
                <h3 className="h6 fw-bold mb-2">Submit a Booking Enquiry</h3>
                <p className="text-secondary small mb-0">
                  Send your preferred move-in date and room preference directly to the property
                  owner without forced upfront payments.
                </p>
              </div>
            </div>
            <div className="col-md-4">
              <div className="card pgc-card h-100 p-4">
                <div className="pgc-stat-label mb-2">Step 3</div>
                <h3 className="h6 fw-bold mb-2">Owner Review & Bed Confirmation</h3>
                <p className="text-secondary small mb-0">
                  The owner contacts you, revalidates bed availability, and confirms a bed
                  reservation and check-in inside PG Connect.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>
    </PublicLayout>
  );
}
