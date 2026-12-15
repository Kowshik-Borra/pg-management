import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { defaultRouteForRole, useAuth } from "../context/AuthContext";

export default function PublicLayout({ children }) {
  const { user, role } = useAuth();
  const [navOpen, setNavOpen] = useState(false);

  return (
    <div className="min-vh-100 d-flex flex-column bg-white">
      <a
        href="#pgc-main-content"
        className="visually-hidden-focusable position-absolute top-0 start-0 m-2 btn btn-primary btn-sm"
        style={{ zIndex: 1100 }}
      >
        Skip to main content
      </a>
      <header className="border-bottom bg-white sticky-top">
        <nav className="navbar navbar-expand-lg bg-white py-2" aria-label="Public site navigation">
          <div className="container">
            <Link to="/" className="navbar-brand fw-bold d-flex align-items-center gap-2 text-dark">
              <img src="/favicon.svg" alt="" width="24" height="24" />
              <span>PG Connect</span>
            </Link>

            <button
              type="button"
              className="navbar-toggler btn-sm"
              aria-label="Toggle navigation"
              aria-expanded={navOpen}
              onClick={() => setNavOpen((v) => !v)}
            >
              <span className="navbar-toggler-icon" />
            </button>

            <div className={`collapse navbar-collapse ${navOpen ? "show" : ""}`}>
              <ul className="navbar-nav me-auto mb-2 mb-lg-0">
                <li className="nav-item">
                  <NavLink
                    to="/"
                    end
                    onClick={() => setNavOpen(false)}
                    className={({ isActive }) =>
                      `nav-link ${isActive ? "fw-semibold text-dark" : "text-secondary"}`
                    }
                  >
                    Home
                  </NavLink>
                </li>
                <li className="nav-item">
                  <NavLink
                    to="/pgs"
                    onClick={() => setNavOpen(false)}
                    className={({ isActive }) =>
                      `nav-link ${isActive ? "fw-semibold text-dark" : "text-secondary"}`
                    }
                  >
                    Explore PGs
                  </NavLink>
                </li>
              </ul>

              <div className="d-flex flex-wrap gap-2 align-items-center">
                {user ? (
                  <Link
                    to={defaultRouteForRole(role)}
                    className="btn btn-primary btn-sm"
                    onClick={() => setNavOpen(false)}
                  >
                    Open Dashboard
                  </Link>
                ) : (
                  <>
                    <Link
                      to="/login"
                      className="btn btn-outline-secondary btn-sm"
                      onClick={() => setNavOpen(false)}
                    >
                      Sign In
                    </Link>
                    <Link
                      to="/register?role=owner"
                      className="btn btn-primary btn-sm"
                      onClick={() => setNavOpen(false)}
                    >
                      List Your PG
                    </Link>
                  </>
                )}
              </div>
            </div>
          </div>
        </nav>
      </header>

      <main id="pgc-main-content" className="flex-grow-1" tabIndex={-1}>
        {children}
      </main>

      <footer className="pgc-footer py-4 mt-5">
        <div className="container">
          <div className="row g-3 align-items-center">
            <div className="col-md-6">
              <div className="fw-semibold text-dark mb-1">PG Connect</div>
              <p className="small text-muted mb-0">
                Multi-owner Paying Guest discovery, live bed availability, and operations platform.
              </p>
            </div>
            <div className="col-md-6 d-flex flex-wrap justify-content-md-end gap-3 small">
              <Link to="/pgs" className="text-decoration-none text-secondary">
                Explore PGs
              </Link>
              <Link to="/login" className="text-decoration-none text-secondary">
                Sign In
              </Link>
              <Link to="/register?role=owner" className="text-decoration-none text-secondary">
                Owner Registration
              </Link>
              <Link to="/privacy" className="text-decoration-none text-secondary">
                Privacy Policy
              </Link>
              <Link to="/terms" className="text-decoration-none text-secondary">
                Terms and Conditions
              </Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
