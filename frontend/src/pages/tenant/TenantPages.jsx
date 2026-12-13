import { useEffect, useState } from "react";
import { apiClient, unwrapData } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatDateTime, formatINR } from "../../utils/formatters";

export function TenantDashboardPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/dashboard/tenant")
      .then((res) => {
        if (active) setData(unwrapData(res));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load tenant dashboard").message);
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

  const stay = data?.current_stay;
  const inv = data?.next_due_invoice;
  const recentPayments = data?.recent_payments || [];

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Tenant Dashboard</h1>
      <div className="row g-3 mb-4">
        <div className="col-md-6">
          <div className="card pgc-stat-card h-100">
            <div className="card-header bg-white fw-semibold">Current Stay</div>
            <div className="card-body">
              {stay ? (
                <>
                  <h5 className="fw-bold mb-1">{stay.property_name}</h5>
                  <p className="mb-2 text-muted small">
                    Room {stay.room_number} • Bed {stay.bed_number}
                  </p>
                  <div className="d-flex justify-content-between align-items-center">
                    <span>Monthly Rent: {formatINR(stay.monthly_rent)}</span>
                    <StatusBadge status={stay.status} />
                  </div>
                </>
              ) : (
                <p className="text-muted mb-0">No active stay assigned yet.</p>
              )}
            </div>
          </div>
        </div>

        <div className="col-md-6">
          <div className="card pgc-stat-card h-100">
            <div className="card-header bg-white fw-semibold">Next Due Invoice</div>
            <div className="card-body">
              {inv ? (
                <>
                  <div className="d-flex justify-content-between align-items-center mb-1">
                    <strong>{inv.invoice_number}</strong>
                    <StatusBadge status={inv.status} />
                  </div>
                  <div className="small text-muted mb-2">Due: {formatDate(inv.due_date)}</div>
                  <div className="fs-5 fw-bold text-primary">{formatINR(inv.balance_due)}</div>
                </>
              ) : (
                <p className="text-muted mb-0">No pending or overdue invoices.</p>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Recent Payments</div>
        {recentPayments.length === 0 ? (
          <div className="card-body text-muted small">No recent payments recorded.</div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Receipt #</th>
                  <th>Paid At</th>
                  <th>Method</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {recentPayments.map((p) => (
                  <tr key={p.id}>
                    <td>{p.receipt_number || p.payment_reference}</td>
                    <td>{formatDateTime(p.paid_at)}</td>
                    <td>{p.payment_method}</td>
                    <td className="fw-semibold">{formatINR(p.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function TenantAccommodationPage() {
  const [stays, setStays] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([apiClient.get("/tenants/me/stays"), apiClient.get("/bookings/me")])
      .then(([sRes, bRes]) => {
        if (!active) return;
        setStays(unwrapData(sRes) || []);
        setBookings(unwrapData(bRes) || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load accommodation details").message);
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

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">My Accommodation & Bookings</h1>

      <div className="card pgc-stat-card mb-4">
        <div className="card-header bg-white fw-semibold">Stay History</div>
        {stays.length === 0 ? (
          <div className="card-body">
            <EmptyState title="No stays found" description="Your bed allocations will appear here." />
          </div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Property</th>
                  <th>Room / Bed</th>
                  <th>Dates</th>
                  <th>Rent</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {stays.map((st) => (
                  <tr key={st.allocation_id}>
                    <td>{st.property_name}</td>
                    <td>
                      Room {st.room_number} / Bed {st.bed_number}
                    </td>
                    <td>
                      {formatDate(st.start_date)} {"->"}{" "}
                      {st.end_date ? formatDate(st.end_date) : "Open"}
                    </td>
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

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Bookings</div>
        {bookings.length === 0 ? (
          <div className="card-body text-muted small">No bookings recorded.</div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Start Date</th>
                  <th>Monthly Rent</th>
                  <th>Agreed Deposit</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {bookings.map((b) => (
                  <tr key={b.id}>
                    <td>{formatDate(b.requested_start_date)}</td>
                    <td>{formatINR(b.agreed_monthly_rent)}</td>
                    <td>{formatINR(b.agreed_deposit)}</td>
                    <td>
                      <StatusBadge status={b.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function TenantActiveStayPage() {
  const [stays, setStays] = useState([]);
  const [deposits, setDeposits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([apiClient.get("/tenants/me/stays"), apiClient.get("/deposits/me")])
      .then(([sRes, dRes]) => {
        if (!active) return;
        setStays(unwrapData(sRes) || []);
        setDeposits(unwrapData(dRes) || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load active stay").message);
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

  const activeStay = stays.find((s) => s.status === "ACTIVE") || stays.find((s) => s.status === "RESERVED");

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Active Stay</h1>
      {!activeStay ? (
        <EmptyState
          title="No Active Stay"
          description="You do not have an active or reserved stay right now."
        />
      ) : (
        <div className="card pgc-stat-card mb-4">
          <div className="card-body">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <h2 className="h5 fw-bold mb-0">{activeStay.property_name}</h2>
              <StatusBadge status={activeStay.status} />
            </div>
            <dl className="row mb-0">
              <dt className="col-sm-3 text-muted">Room / Bed</dt>
              <dd className="col-sm-9">
                Room {activeStay.room_number} • Bed {activeStay.bed_number}
              </dd>
              <dt className="col-sm-3 text-muted">Start Date</dt>
              <dd className="col-sm-9">{formatDate(activeStay.start_date)}</dd>
              <dt className="col-sm-3 text-muted">Monthly Rent</dt>
              <dd className="col-sm-9 fw-semibold">{formatINR(activeStay.monthly_rent)}</dd>
              <dt className="col-sm-3 text-muted">Checked In At</dt>
              <dd className="col-sm-9">{formatDateTime(activeStay.checked_in_at)}</dd>
            </dl>
          </div>
        </div>
      )}

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Security Deposits</div>
        {deposits.length === 0 ? (
          <div className="card-body text-muted small">No security deposits on record.</div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Agreed</th>
                  <th>Available Balance</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {deposits.map((d) => (
                  <tr key={d.id}>
                    <td>{formatINR(d.agreed_amount)}</td>
                    <td className="fw-semibold">{formatINR(d.current_balance)}</td>
                    <td>
                      <StatusBadge status={d.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function TenantRentReceiptsPage() {
  const { showError } = useToast();
  const [invoices, setInvoices] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([apiClient.get("/rent/my-invoices"), apiClient.get("/rent/my-payments")])
      .then(([invRes, payRes]) => {
        if (!active) return;
        setInvoices(unwrapData(invRes) || []);
        setPayments(unwrapData(payRes) || []);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load rent and receipts").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleDownloadReceipt(payment) {
    try {
      const res = await apiClient.get(`/rent/payments/${payment.id}/receipt`, {
        responseType: "blob",
      });
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${payment.receipt_number || "receipt"}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showError(extractApiError(err, "Failed to download receipt").message);
    }
  }

  if (loading) return <LoadingSpinner />;
  if (error) return <div className="alert alert-danger">{error}</div>;

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Rent Invoices & Receipts</h1>

      <div className="card pgc-stat-card mb-4">
        <div className="card-header bg-white fw-semibold">My Rent Invoices</div>
        {invoices.length === 0 ? (
          <div className="card-body text-muted small">No invoices issued yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Invoice #</th>
                  <th>Month</th>
                  <th>Due Date</th>
                  <th>Billed</th>
                  <th>Paid</th>
                  <th>Balance</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td>{inv.invoice_number}</td>
                    <td>{formatDate(inv.billing_month)}</td>
                    <td>{formatDate(inv.due_date)}</td>
                    <td>{formatINR(inv.amount_due)}</td>
                    <td>{formatINR(inv.amount_paid)}</td>
                    <td className="fw-semibold">{formatINR(inv.balance_due)}</td>
                    <td>
                      <StatusBadge status={inv.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Payment Receipts</div>
        {payments.length === 0 ? (
          <div className="card-body text-muted small">No payment receipts available yet.</div>
        ) : (
          <div className="table-responsive">
            <table className="table table-sm mb-0">
              <thead>
                <tr>
                  <th>Receipt #</th>
                  <th>Paid At</th>
                  <th>Method</th>
                  <th>Amount</th>
                  <th>Receipt</th>
                </tr>
              </thead>
              <tbody>
                {payments.map((p) => (
                  <tr key={p.id}>
                    <td>{p.receipt_number || p.payment_reference}</td>
                    <td>{formatDateTime(p.paid_at)}</td>
                    <td>{p.payment_method}</td>
                    <td>{formatINR(p.amount)}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm btn-outline-primary"
                        onClick={() => handleDownloadReceipt(p)}
                      >
                        Download PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function TenantProfilePage() {
  const { user } = useAuth();
  return (
    <div>
      <h1 className="h4 fw-bold mb-3">My Profile</h1>
      <div className="card pgc-stat-card">
        <div className="card-body">
          <dl className="row mb-0">
            <dt className="col-sm-3 text-muted">Full Name</dt>
            <dd className="col-sm-9">{user?.full_name}</dd>
            <dt className="col-sm-3 text-muted">Email</dt>
            <dd className="col-sm-9">{user?.email}</dd>
            <dt className="col-sm-3 text-muted">Phone</dt>
            <dd className="col-sm-9">{user?.phone || "-"}</dd>
            <dt className="col-sm-3 text-muted">Status</dt>
            <dd className="col-sm-9">
              <StatusBadge status={user?.status} />
            </dd>
          </dl>
        </div>
      </div>
    </div>
  );
}
