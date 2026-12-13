import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiClient, unwrapData } from "../../api/client";
import LoadingSpinner from "../../components/LoadingSpinner";
import PublicLayout from "../../components/PublicLayout";
import WeeklyMenuGrid from "../../components/WeeklyMenuGrid";
import { extractApiError, formatINR } from "../../utils/formatters";

const FOOD_LABELS = {
  INCLUDED: "Included in Monthly Rent",
  OPTIONAL: "Optional Meal Plan",
  NOT_AVAILABLE: "No Meal Service Listed",
};

export default function PublicFoodMenuPage() {
  const { slug } = useParams();
  const [menu, setMenu] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!slug) return;
    let active = true;
    setLoading(true);
    apiClient
      .get(`/public/properties/${slug}/food-menu`)
      .then((res) => {
        if (active) setMenu(unwrapData(res));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Weekly menu not found").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  return (
    <PublicLayout>
      <div className="container py-4">
        <div className="mb-3 small">
          <Link to={`/pgs/${slug}`} className="text-decoration-none text-secondary">
            Back to Property Details
          </Link>
        </div>

        {loading ? (
          <LoadingSpinner label="Loading weekly food menu..." />
        ) : error || !menu ? (
          <div className="alert alert-danger">{error || "Unable to load weekly menu."}</div>
        ) : (
          <div className="card pgc-card p-4">
            <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
              <div>
                <h1 className="h3 fw-bold mb-1">{menu.property_name}: Weekly Food Menu</h1>
                <p className="text-secondary small mb-0">
                  {FOOD_LABELS[menu.food_availability] || menu.food_availability}
                  {menu.food_availability === "OPTIONAL" && Number(menu.food_monthly_charge) > 0
                    ? ` (${formatINR(menu.food_monthly_charge)} / month)`
                    : ""}
                </p>
              </div>
              <Link to={`/pgs/${menu.property_slug}`} className="btn btn-outline-primary btn-sm">
                View Rooms & Availability
              </Link>
            </div>

            {menu.notes ? (
              <div className="border rounded p-3 bg-light small mb-3">
                <strong>Meal Notes:</strong> {menu.notes}
              </div>
            ) : null}

            <WeeklyMenuGrid items={menu.is_published ? menu.items : []} />
          </div>
        )}
      </div>
    </PublicLayout>
  );
}
