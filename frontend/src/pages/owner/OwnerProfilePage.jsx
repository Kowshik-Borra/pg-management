import { useState } from "react";
import { apiClient } from "../../api/client";
import StatusBadge from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { extractApiError } from "../../utils/formatters";

export default function OwnerProfilePage() {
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
      <h1 className="h4 fw-bold mb-3">Owner Settings & Profile</h1>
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

            <dt className="col-sm-3 text-muted">Role</dt>
            <dd className="col-sm-9">
              <StatusBadge status={user?.role} />
            </dd>

            <dt className="col-sm-3 text-muted">Account Status</dt>
            <dd className="col-sm-9">
              <StatusBadge status={user?.status} />
            </dd>

            <dt className="col-sm-3 text-muted">Owner ID</dt>
            <dd className="col-sm-9">
              <code>{user?.owner_id || "-"}</code>
            </dd>
          </dl>
        </div>
      </div>
    </div>
  );
}
