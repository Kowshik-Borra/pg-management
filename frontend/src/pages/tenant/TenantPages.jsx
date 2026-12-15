import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import EmptyState from "../../components/EmptyState";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDate, formatDateTime, formatINR } from "../../utils/formatters";

const ONBOARDING_COPY = {
  NOT_LINKED: {
    label: "Not Linked to a PG",
    description:
      "You have not joined a PG property yet. Browse published listings, check live bed availability, and submit a booking enquiry to get started.",
  },
  ENQUIRY_PENDING: {
    label: "Booking Pending",
    description:
      "Your PG booking or stay reservation is being finalized by the property owner. Once checked in, your stay and rent details will appear here.",
  },
  STAY_ACTIVE: {
    label: "Active Stay",
    description: "Your stay is active. Track monthly rent invoices, payment receipts, and accommodation details below.",
  },
  STAY_COMPLETED: {
    label: "Previous Stay Completed",
    description: "Your previous stay has checked out. Historical invoices, receipts, and stay records remain available.",
  },
};

export function TenantDashboardPage() {
  const { user } = useAuth();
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
  const onboardingState = data?.onboarding_state || (stay ? "STAY_ACTIVE" : "NOT_LINKED");
  const stateInfo = ONBOARDING_COPY[onboardingState] || ONBOARDING_COPY.NOT_LINKED;

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 className="h4 fw-bold mb-1">Tenant Dashboard</h1>
          {user?.full_name ? (
            <p className="text-muted small mb-0">Signed in as {user.full_name}</p>
          ) : null}
        </div>
        <span className="pgc-badge border text-dark bg-light">{stateInfo.label}</span>
      </div>

      {!stay ? (
        <div className="card pgc-stat-card mb-4">
          <div className="card-body">
            <h2 className="h6 fw-bold mb-1">Welcome to PG Connect</h2>
            <p className="text-secondary small mb-3">{stateInfo.description}</p>
            <div className="d-flex flex-wrap gap-2">
              <Link to="/pgs" className="btn btn-primary btn-sm">
                Find a PG
              </Link>
              <Link to="/tenant/enquiries" className="btn btn-outline-primary btn-sm">
                My Enquiries
              </Link>
              <Link to="/tenant/accommodation" className="btn btn-outline-secondary btn-sm">
                View My Accommodation
              </Link>
            </div>
          </div>
        </div>
      ) : null}

      <div className="row g-3 mb-4">
        <div className="col-md-6">
          <div className="card pgc-stat-card h-100">
            <div className="card-header bg-white fw-semibold">Current Stay</div>
            <div className="card-body">
              {stay ? (
                <>
                  <h5 className="fw-bold mb-1">{stay.property_name}</h5>
                  <p className="mb-2 text-muted small">
                    Room {stay.room_number} / Bed {stay.bed_number}
                  </p>
                  <div className="d-flex justify-content-between align-items-center">
                    <span>Monthly Rent: {formatINR(stay.monthly_rent)}</span>
                    <StatusBadge status={stay.status} />
                  </div>
                </>
              ) : (
                <p className="text-muted small mb-0">
                  No active PG stay yet. Your room and bed allocation will appear here after
                  owner check-in.
                </p>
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
                <p className="text-muted small mb-0">
                  No pending or overdue invoices right now.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="card pgc-stat-card">
        <div className="card-header bg-white fw-semibold">Recent Payments</div>
        {recentPayments.length === 0 ? (
          <div className="card-body text-muted small">
            No rent payments recorded yet. Receipts become downloadable here once payments are
            posted.
          </div>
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

export function TenantEnquiriesPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [claimToken, setClaimToken] = useState("");
  const [claiming, setClaiming] = useState(false);
  const [claimError, setClaimError] = useState("");
  const [withdrawTarget, setWithdrawTarget] = useState(null);
  const [withdrawing, setWithdrawing] = useState(false);

  const loadEnquiries = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/inquiries/me", {
        params: { page, page_size: 10, status: statusFilter || undefined },
      });
      const env = unwrapEnvelope(res);
      setRows(env?.data || []);
      setMeta(env?.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load your booking enquiries").message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadEnquiries();
  }, [loadEnquiries]);

  async function handleClaimSubmit(e) {
    e.preventDefault();
    const cleaned = claimToken.trim();
    if (!cleaned) {
      setClaimError("Enter the single-use claim code provided when you submitted the enquiry.");
      return;
    }
    setClaimError("");
    setClaiming(true);
    try {
      await apiClient.post("/inquiries/claim", { claim_token: cleaned });
      showSuccess("Guest enquiry linked to your account");
      setClaimToken("");
      setPage(1);
      await loadEnquiries();
    } catch (err) {
      setClaimError(extractApiError(err, "Could not claim booking enquiry").message);
    } finally {
      setClaiming(false);
    }
  }

  async function handleWithdrawConfirm() {
    if (!withdrawTarget) return;
    setWithdrawing(true);
    try {
      await apiClient.post(`/inquiries/me/${withdrawTarget.id}/withdraw`);
      showSuccess("Booking enquiry withdrawn");
      setWithdrawTarget(null);
      await loadEnquiries();
    } catch (err) {
      showError(extractApiError(err, "Failed to withdraw enquiry").message);
    } finally {
      setWithdrawing(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 className="h4 fw-bold mb-1">My Enquiries</h1>
          <p className="text-muted small mb-0">
            Track booking enquiries you submitted and review owner responses.
          </p>
        </div>
        <div className="d-flex flex-wrap gap-2">
          <select
            aria-label="Filter my enquiries by status"
            className="form-select form-select-sm w-auto"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Statuses</option>
            <option value="NEW">New</option>
            <option value="CONTACTED">Contacted</option>
            <option value="APPROVED">Approved</option>
            <option value="CONVERTED">Converted</option>
            <option value="WITHDRAWN">Withdrawn</option>
            <option value="REJECTED">Rejected</option>
          </select>
          <Link to="/pgs" className="btn btn-primary btn-sm">
            Find a PG
          </Link>
        </div>
      </div>

      {/* Secure Guest Enquiry Claim Box */}
      <div className="card pgc-stat-card mb-4">
        <div className="card-body">
          <form onSubmit={handleClaimSubmit} className="row g-2 align-items-end">
            <div className="col-md-8">
              <label htmlFor="claim-guest-code" className="form-label small fw-semibold mb-1">
                Submitted an enquiry before signing up? Enter your Claim Code
              </label>
              <input
                id="claim-guest-code"
                type="text"
                className="form-control form-control-sm"
                placeholder="Paste your single-use enquiry claim code"
                value={claimToken}
                onChange={(e) => setClaimToken(e.target.value)}
              />
            </div>
            <div className="col-md-4">
              <button type="submit" className="btn btn-outline-primary btn-sm w-100" disabled={claiming}>
                {claiming ? "Linking..." : "Claim Guest Enquiry"}
              </button>
            </div>
          </form>
          {claimError ? (
            <div className="alert alert-danger py-2 small mt-2 mb-0" role="alert">
              {claimError}
            </div>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="alert alert-danger" role="alert">
          {error}
        </div>
      ) : null}

      {loading ? (
        <LoadingSpinner label="Loading your enquiries..." />
      ) : rows.length === 0 ? (
        <div className="card pgc-stat-card">
          <div className="card-body">
            <EmptyState
              title="No enquiries recorded yet"
              description="Browse published PG listings, compare rooms and weekly meal schedules, and send a booking enquiry without immediate payment commitments."
              action={
                <Link to="/pgs" className="btn btn-outline-primary btn-sm">
                  Browse Available PGs
                </Link>
              }
            />
          </div>
        </div>
      ) : (
        <div className="d-flex flex-column gap-3">
          {rows.map((inq) => {
            const loc = [inq.property_locality, inq.property_city].filter(Boolean).join(", ");
            const canWithdraw = ["NEW", "CONTACTED", "APPROVED"].includes(inq.status);
            return (
              <article key={inq.id} className="card pgc-card overflow-hidden">
                <div className="row g-0 align-items-stretch">
                  <div className="col-md-3">
                    {inq.property_image_url ? (
                      <img
                        src={inq.property_image_url}
                        alt={inq.property_name}
                        className="w-100 h-100"
                        style={{ minHeight: "148px", maxHeight: "200px", objectFit: "cover" }}
                      />
                    ) : (
                      <div
                        className="w-100 h-100 d-flex align-items-center justify-content-center text-muted small border-end"
                        style={{ minHeight: "148px", backgroundColor: "var(--pgc-bg-muted)" }}
                      >
                        Property photo pending
                      </div>
                    )}
                  </div>
                  <div className="col-md-9">
                    <div className="card-body d-flex flex-column h-100">
                      <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
                        <div>
                          <h2 className="h6 fw-bold mb-0">
                            <Link
                              to={`/pgs/${inq.property_slug}`}
                              className="text-decoration-none text-dark"
                            >
                              {inq.property_name}
                            </Link>
                          </h2>
                          <div className="small text-muted">{loc || inq.property_city}</div>
                        </div>
                        <StatusBadge status={inq.status} />
                      </div>

                      <div className="row g-2 small text-secondary mb-2">
                        <div className="col-sm-4">
                          <strong>Submitted:</strong> {formatDateTime(inq.created_at)}
                        </div>
                        <div className="col-sm-4">
                          <strong>Move-in Date:</strong> {formatDate(inq.preferred_move_in_date)}
                        </div>
                        <div className="col-sm-4">
                          <strong>Room Sharing:</strong> {inq.preferred_room_type || "Any Sharing"}
                        </div>
                      </div>

                      {inq.message ? (
                        <p className="small text-secondary mb-2">
                          <strong>Your Note:</strong> {inq.message}
                        </p>
                      ) : null}

                      {inq.owner_notes ? (
                        <div className="border rounded p-2 bg-light small mb-2">
                          <strong>Owner Response:</strong> {inq.owner_notes}
                        </div>
                      ) : null}

                      <div className="mt-auto pt-2 d-flex flex-wrap justify-content-between align-items-center gap-2">
                        <div className="d-flex flex-wrap gap-2">
                          <Link
                            to={`/pgs/${inq.property_slug}`}
                            className="btn btn-outline-secondary btn-sm"
                          >
                            View Property
                          </Link>
                          {inq.status === "CONVERTED" ? (
                            <Link
                              to="/tenant/accommodation"
                              className="btn btn-outline-primary btn-sm"
                            >
                              View Booking Status
                            </Link>
                          ) : null}
                        </div>
                        {canWithdraw ? (
                          <button
                            type="button"
                            className="btn btn-outline-danger btn-sm"
                            onClick={() => setWithdrawTarget(inq)}
                          >
                            Withdraw Enquiry
                          </button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                </div>
              </article>
            );
          })}

          {meta && meta.total_pages > 1 ? (
            <div className="d-flex justify-content-between align-items-center pt-2">
              <small className="text-muted">
                Page {meta.page} of {meta.total_pages}
              </small>
              <div className="btn-group btn-group-sm">
                <button
                  type="button"
                  className="btn btn-outline-secondary"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="btn btn-outline-secondary"
                  disabled={page >= meta.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          ) : null}
        </div>
      )}

      <ConfirmModal
        show={Boolean(withdrawTarget)}
        title="Withdraw Booking Enquiry"
        message={`Withdraw your enquiry for "${withdrawTarget?.property_name}"? The PG owner will see that you are no longer applying.`}
        confirmLabel="Withdraw Enquiry"
        confirmVariant="danger"
        submitting={withdrawing}
        onConfirm={handleWithdrawConfirm}
        onCancel={() => setWithdrawTarget(null)}
      />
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
            <EmptyState
              title="No stays recorded yet"
              description="Once a PG owner confirms your booking and completes check-in, your bed allocations will appear here."
              action={
                <Link to="/pgs" className="btn btn-outline-primary btn-sm">
                  Find a PG
                </Link>
              }
            />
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
          <div className="card-body">
            <EmptyState
              title="No bookings recorded yet"
              description="After a PG owner reviews your booking enquiry and confirms availability, your reservation appears here."
              action={
                <div className="d-flex justify-content-center gap-2">
                  <Link to="/tenant/enquiries" className="btn btn-outline-primary btn-sm">
                    View My Enquiries
                  </Link>
                  <Link to="/pgs" className="btn btn-outline-secondary btn-sm">
                    Find a PG
                  </Link>
                </div>
              }
            />
          </div>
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
          description="You do not have an active or reserved PG bed allocation right now. Explore listings to submit a booking enquiry."
          action={
            <Link to="/pgs" className="btn btn-primary btn-sm">
              Browse PG Properties
            </Link>
          }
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
          <div className="card-body">
            <EmptyState
              title="No security deposits on record"
              description="Deposit balances and deduction or refund ledger entries appear here once your PG owner records your stay deposit."
            />
          </div>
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
          <div className="card-body">
            <EmptyState
              title="No rent invoices yet"
              description="Rent invoices are generated once an active PG stay begins."
              action={
                <Link to="/pgs" className="btn btn-outline-primary btn-sm">
                  Explore PGs
                </Link>
              }
            />
          </div>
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
          <div className="card-body">
            <EmptyState
              title="No payment receipts yet"
              description="Downloadable PDF rent receipts appear here once your PG owner records a payment."
            />
          </div>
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
  const { showSuccess, showError } = useToast();
  const [resending, setResending] = useState(false);

  const handleResendVerification = async () => {
    if (!user?.email) return;
    setResending(true);
    try {
      await apiClient.post("/auth/resend-verification", { email: user.email });
      showSuccess("Verification email sent if account is still unverified.");
    } catch (err) {
      showError(extractApiError(err).message);
    } finally {
      setResending(false);
    }
  };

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
            <dt className="col-sm-3 text-muted">Email Verification</dt>
            <dd className="col-sm-9 d-flex align-items-center gap-2 flex-wrap">
              <StatusBadge status={user?.is_verified ? "VERIFIED" : "UNVERIFIED"} />
              {!user?.is_verified && user?.email ? (
                <button
                  type="button"
                  className="btn btn-sm btn-outline-primary"
                  disabled={resending}
                  onClick={handleResendVerification}
                >
                  {resending ? "Sending..." : "Resend Verification Email"}
                </button>
              ) : null}
            </dd>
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
