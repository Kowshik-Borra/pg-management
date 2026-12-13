import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData } from "../../api/client";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import RevenueExpenseChart from "../../components/RevenueExpenseChart";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatINR } from "../../utils/formatters";

export default function OwnerReportsPage() {
  const { showError } = useToast();
  const [properties, setProperties] = useState([]);
  const [propertyId, setPropertyId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const [revReport, setRevReport] = useState(null);
  const [expReport, setExpReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiClient
      .get("/properties", { params: { page: 1, page_size: 100 } })
      .then((res) => setProperties(unwrapData(res) || []))
      .catch(() => {});
  }, []);

  const loadReports = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = {
        property_id: propertyId || undefined,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      };
      const [rRes, eRes] = await Promise.all([
        apiClient.get("/reports/revenue", { params }),
        apiClient.get("/reports/expenses", { params }),
      ]);
      setRevReport(unwrapData(rRes));
      setExpReport(unwrapData(eRes));
    } catch (err) {
      setError(extractApiError(err, "Failed to load financial reports").message);
    } finally {
      setLoading(false);
    }
  }, [propertyId, startDate, endDate]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  async function handleExportExcel() {
    try {
      const res = await apiClient.get("/reports/export", {
        params: {
          property_id: propertyId || undefined,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        },
        responseType: "blob",
      });
      const blob = new Blob([res.data], {
        type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "pg_connect_financial_report.xlsx";
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showError(extractApiError(err, "Failed to export Excel report").message);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Financial Reports</h1>
        <button type="button" className="btn btn-success btn-sm" onClick={handleExportExcel}>
          Export Excel (.xlsx)
        </button>
      </div>

      <div className="card pgc-stat-card mb-4">
        <div className="card-body row g-2 align-items-end">
          <div className="col-md-4">
            <FormField
              name="rep_prop"
              label="Property"
              type="select"
              className="mb-0"
              value={propertyId}
              options={[
                { value: "", label: "All Properties" },
                ...properties.map((p) => ({ value: p.id, label: p.name })),
              ]}
              onChange={(e) => setPropertyId(e.target.value)}
            />
          </div>
          <div className="col-md-3">
            <FormField
              name="rep_start"
              label="Start Date"
              type="date"
              className="mb-0"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </div>
          <div className="col-md-3">
            <FormField
              name="rep_end"
              label="End Date"
              type="date"
              className="mb-0"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>
        </div>
      </div>

      {error ? <div className="alert alert-danger">{error}</div> : null}

      {loading ? (
        <LoadingSpinner />
      ) : (
        <>
          <div className="row g-3 mb-4">
            <div className="col-6 col-md-3">
              <div className="card pgc-stat-card">
                <div className="card-body">
                  <div className="pgc-stat-label">Total Billed</div>
                  <div className="pgc-stat-value fs-5">{formatINR(revReport?.total_billed)}</div>
                </div>
              </div>
            </div>
            <div className="col-6 col-md-3">
              <div className="card pgc-stat-card">
                <div className="card-body">
                  <div className="pgc-stat-label">Collected Revenue</div>
                  <div className="pgc-stat-value fs-5">{formatINR(revReport?.total_collected)}</div>
                </div>
              </div>
            </div>
            <div className="col-6 col-md-3">
              <div className="card pgc-stat-card">
                <div className="card-body">
                  <div className="pgc-stat-label">Outstanding Rent</div>
                  <div className="pgc-stat-value fs-5">{formatINR(revReport?.total_outstanding)}</div>
                </div>
              </div>
            </div>
            <div className="col-6 col-md-3">
              <div className="card pgc-stat-card">
                <div className="card-body">
                  <div className="pgc-stat-label">Total Expenses</div>
                  <div className="pgc-stat-value fs-5">{formatINR(expReport?.total_expenses)}</div>
                </div>
              </div>
            </div>
          </div>

          <RevenueExpenseChart monthly={revReport?.monthly || []} />

          <div className="card pgc-stat-card mb-4">
            <div className="card-header bg-white fw-semibold">Monthly Revenue Breakdown</div>
            <div className="table-responsive">
              <table className="table table-sm mb-0">
                <thead>
                  <tr>
                    <th>Month</th>
                    <th>Billed</th>
                    <th>Collected</th>
                    <th>Outstanding</th>
                  </tr>
                </thead>
                <tbody>
                  {(revReport?.monthly || []).map((m) => (
                    <tr key={m.month}>
                      <td>{m.month}</td>
                      <td>{formatINR(m.billed)}</td>
                      <td>{formatINR(m.collected)}</td>
                      <td>{formatINR(m.outstanding)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card pgc-stat-card mb-4">
            <div className="card-header bg-white fw-semibold">Property-Level Profitability</div>
            <div className="table-responsive">
              <table className="table table-sm mb-0">
                <thead>
                  <tr>
                    <th>Property</th>
                    <th>Collected Revenue</th>
                    <th>Expenses</th>
                    <th>Net Operating Income</th>
                  </tr>
                </thead>
                <tbody>
                  {(expReport?.profitability || []).map((p) => (
                    <tr key={p.property_id}>
                      <td>{p.property_name}</td>
                      <td>{formatINR(p.collected_revenue)}</td>
                      <td>{formatINR(p.total_expenses)}</td>
                      <td className="fw-semibold">{formatINR(p.net_operating_income)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card pgc-stat-card">
            <div className="card-header bg-white fw-semibold">Expenses by Category & Month</div>
            <div className="table-responsive">
              <table className="table table-sm mb-0">
                <thead>
                  <tr>
                    <th>Month</th>
                    <th>Category</th>
                    <th>Total</th>
                  </tr>
                </thead>
                <tbody>
                  {(expReport?.breakdown || []).map((b, idx) => (
                    <tr key={`${b.month}-${b.category}-${idx}`}>
                      <td>{b.month}</td>
                      <td>{b.category}</td>
                      <td>{formatINR(b.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
