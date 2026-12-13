import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient, unwrapData } from "../../api/client";
import LoadingSpinner from "../../components/LoadingSpinner";
import { extractApiError, formatINR } from "../../utils/formatters";

export default function OwnerDashboardPage() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/dashboard/owner")
      .then((res) => {
        if (active) setStats(unwrapData(res));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load owner dashboard").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingSpinner />;
  if (error) return <div className="alert alert-danger">{error}</div>;

  const cards = [
    { label: "Properties (Active / Total)", value: `${stats?.active_properties ?? 0} / ${stats?.total_properties ?? 0}` },
    { label: "Total Rooms", value: stats?.total_rooms ?? 0 },
    { label: "Occupancy %", value: `${stats?.occupancy_percentage ?? 0}%` },
    { label: "Active / Total Tenants", value: `${stats?.active_tenants ?? 0} / ${stats?.total_tenants ?? 0}` },
    { label: "Monthly Income", value: formatINR(stats?.monthly_income) },
    { label: "Pending Rent", value: formatINR(stats?.pending_rent) },
    { label: "Monthly Expenses", value: formatINR(stats?.monthly_expenses) },
    { label: "Net Operating Income", value: formatINR(stats?.net_operating_income) },
  ];

  const bedRows = [
    { status: "Available", count: stats?.available_beds ?? 0 },
    { status: "Reserved", count: stats?.reserved_beds ?? 0 },
    { status: "Occupied", count: stats?.occupied_beds ?? 0 },
    { status: "Maintenance", count: stats?.maintenance_beds ?? 0 },
    { status: "Total Beds", count: stats?.total_beds ?? 0 },
  ];

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">PG Owner Dashboard</h1>
        <div className="d-flex gap-2">
          <Link to="/owner/properties" className="btn btn-sm btn-primary">
            Manage Properties
          </Link>
          <Link to="/owner/rent" className="btn btn-sm btn-outline-primary">
            Rent & Invoices
          </Link>
        </div>
      </div>

      <div className="row g-3 mb-4">
        {cards.map((c) => (
          <div key={c.label} className="col-6 col-md-3">
            <div className="card pgc-stat-card h-100">
              <div className="card-body">
                <div className="pgc-stat-label mb-1">{c.label}</div>
                <div className="pgc-stat-value fs-5">{c.value}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Bed Inventory Summary</div>
        <div className="table-responsive">
          <table className="table table-sm mb-0">
            <thead className="table-light">
              <tr>
                <th>Bed Status</th>
                <th>Count</th>
              </tr>
            </thead>
            <tbody>
              {bedRows.map((r) => (
                <tr key={r.status}>
                  <td>{r.status}</td>
                  <td className="fw-semibold">{r.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
