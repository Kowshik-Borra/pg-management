import { Link } from "react-router-dom";
import { defaultRouteForRole, useAuth } from "../context/AuthContext";

function ErrorShell({ code, title, message }) {
  const { user, role } = useAuth();
  const homePath = user ? defaultRouteForRole(role) : "/login";

  return (
    <div className="container py-5">
      <div className="row justify-content-center">
        <div className="col-md-6">
          <div className="card pgc-stat-card shadow-sm p-4 text-center">
            <div className="display-4 fw-bold text-secondary mb-2">{code}</div>
            <h1 className="h4 fw-bold mb-2">{title}</h1>
            <p className="text-muted mb-4">{message}</p>
            <div className="d-flex justify-content-center gap-2">
              <Link to={homePath} className="btn btn-primary">
                {user ? "Go to Dashboard" : "Go to Login"}
              </Link>
              <Link to="/login" className="btn btn-outline-secondary">
                Sign In
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function UnauthorizedPage() {
  return (
    <ErrorShell
      code="401"
      title="Session Expired or Unauthorized"
      message="Please sign in again to continue accessing PG Connect."
    />
  );
}

export function ForbiddenPage() {
  return (
    <ErrorShell
      code="403"
      title="Access Denied"
      message="You do not have permission to view this page with your current role."
    />
  );
}

export function NotFoundPage() {
  return (
    <ErrorShell
      code="404"
      title="Page Not Found"
      message="The page you requested does not exist or has been moved."
    />
  );
}
