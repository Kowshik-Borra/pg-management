import { Link } from "react-router-dom";
import { formatINR } from "../utils/formatters";

const PG_TYPE_LABELS = {
  MENS: "Men's PG",
  WOMENS: "Women's PG",
  CO_LIVING: "Co-Living",
};

const FOOD_LABELS = {
  INCLUDED: "Food Included",
  OPTIONAL: "Food Optional",
  NOT_AVAILABLE: "No Meal Plan",
};

export default function PropertyCard({ property, queryString = "" }) {
  const detailHref = queryString
    ? `/pgs/${property.slug}?${queryString}`
    : `/pgs/${property.slug}`;

  const locationLabel = [property.locality, property.city].filter(Boolean).join(", ");
  const hasAvail = (property.available_beds || 0) > 0;

  return (
    <article className="card pgc-card pgc-card-interactive h-100 overflow-hidden">
      <Link to={detailHref} className="text-decoration-none">
        {property.primary_image_url ? (
          <img
            src={property.primary_image_url}
            alt={property.name}
            className="w-100"
            style={{ height: "196px", objectFit: "cover" }}
            loading="lazy"
          />
        ) : (
          <div
            className="d-flex align-items-center justify-content-center text-muted small border-bottom"
            style={{ height: "196px", backgroundColor: "var(--pgc-bg-muted)" }}
          >
            Owner photo pending
          </div>
        )}
      </Link>

      <div className="card-body d-flex flex-column">
        <div className="d-flex justify-content-between align-items-center gap-2 mb-2">
          <span className="pgc-badge border text-dark bg-light">
            {PG_TYPE_LABELS[property.property_type] || property.property_type}
          </span>
          <span
            className={`pgc-badge ${
              hasAvail ? "text-bg-success" : "text-bg-secondary"
            }`}
          >
            {property.available_beds} / {property.total_beds} beds available
          </span>
        </div>

        <h3 className="h6 fw-bold mb-1">
          <Link to={detailHref} className="text-decoration-none text-dark">
            {property.name}
          </Link>
        </h3>

        <p className="text-secondary small mb-2">{locationLabel || property.city}</p>

        {property.tagline ? (
          <p className="text-muted small mb-3">{property.tagline}</p>
        ) : null}

        <div className="small text-secondary mb-3 d-flex flex-wrap gap-2">
          <span>{FOOD_LABELS[property.food_availability] || property.food_availability}</span>
          {(property.sharing_types || []).length > 0 ? (
            <span>Sharing: {property.sharing_types.join(", ")}</span>
          ) : null}
        </div>

        {(property.amenities || []).length > 0 ? (
          <div className="d-flex flex-wrap gap-1 mb-3">
            {property.amenities.slice(0, 4).map((am) => (
              <span
                key={am.id || am.code}
                className="pgc-badge border text-secondary bg-white"
              >
                {am.label}
              </span>
            ))}
          </div>
        ) : null}

        <div className="mt-auto pt-3 border-top d-flex justify-content-between align-items-center gap-2">
          <div>
            <div className="pgc-stat-label">Starting From</div>
            <div className="fw-bold text-dark tabular-nums">
              {property.min_monthly_rent !== null && property.min_monthly_rent !== undefined
                ? `${formatINR(property.min_monthly_rent)} / mo`
                : "Contact owner"}
            </div>
          </div>
          <Link to={detailHref} className="btn btn-outline-primary btn-sm">
            View Details
          </Link>
        </div>
      </div>
    </article>
  );
}
