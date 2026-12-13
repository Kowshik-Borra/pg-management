import StatusBadge from "../../components/StatusBadge";
import { useAuth } from "../../context/AuthContext";

export default function OwnerProfilePage() {
  const { user } = useAuth();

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
