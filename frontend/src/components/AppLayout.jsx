import { useCallback, useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { apiClient, unwrapData } from "../api/client";
import { useAuth } from "../context/AuthContext";

const ROLE_NAV_ITEMS = {
  SUPER_ADMIN: [
    { to: "/admin/dashboard", label: "Dashboard" },
    { to: "/admin/owners", label: "Owners" },
    { to: "/admin/properties", label: "Properties" },
    { to: "/admin/users", label: "Users" },
    { to: "/admin/audit-logs", label: "Audit Logs" },
    { to: "/notifications", label: "Notifications" },
  ],
  PG_OWNER: [
    { to: "/owner/dashboard", label: "Dashboard" },
    { to: "/owner/properties", label: "Properties" },
    { to: "/owner/listings", label: "Public Listing" },
    { to: "/owner/food-menu", label: "Food Menu" },
    { to: "/owner/inquiries", label: "Enquiries" },
    { to: "/owner/structure", label: "Buildings & Rooms" },
    { to: "/owner/tenants", label: "Tenants" },
    { to: "/owner/bookings", label: "Bookings" },
    { to: "/owner/stays", label: "Active Stays" },
    { to: "/owner/rent", label: "Rent & Payments" },
    { to: "/owner/deposits", label: "Deposits" },
    { to: "/owner/expenses", label: "Expenses" },
    { to: "/owner/complaints", label: "Complaints" },
    { to: "/owner/reports", label: "Reports" },
    { to: "/notifications", label: "Notifications" },
    { to: "/owner/profile", label: "Settings / Profile" },
  ],
  TENANT: [
    { to: "/tenant/dashboard", label: "Dashboard" },
    { to: "/pgs", label: "Find a PG" },
    { to: "/tenant/enquiries", label: "My Enquiries" },
    { to: "/tenant/accommodation", label: "My Accommodation" },
    { to: "/tenant/active-stay", label: "Active Stay" },
    { to: "/tenant/rent", label: "Rent & Receipts" },
    { to: "/tenant/complaints", label: "Complaints" },
    { to: "/notifications", label: "Notifications" },
    { to: "/tenant/profile", label: "Profile" },
  ],
};

function SidebarNav({ items, unreadCount, onNavigate }) {
  return (
    <nav aria-label="Primary navigation" className="nav flex-column gap-1">
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          onClick={onNavigate}
          className={({ isActive }) => `nav-link d-flex align-items-center justify-content-between ${isActive ? "active" : ""}`}
        >
          <span>{item.label}</span>
          {item.to === "/notifications" && unreadCount > 0 ? (
            <span className="pgc-badge text-bg-warning text-dark">{unreadCount}</span>
          ) : null}
        </NavLink>
      ))}
    </nav>
  );
}

export default function AppLayout() {
  const { user, role, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadUnread = useCallback(async () => {
    if (!user) return;
    try {
      const res = await apiClient.get("/notifications/unread-count");
      const data = unwrapData(res);
      setUnreadCount(Number(data?.unread_count || 0));
    } catch {
      // Non-blocking background count
    }
  }, [user]);

  useEffect(() => {
    loadUnread();
    const handler = () => loadUnread();
    window.addEventListener("pgc:notifications-updated", handler);
    return () => window.removeEventListener("pgc:notifications-updated", handler);
  }, [loadUnread]);

  const navItems = ROLE_NAV_ITEMS[role] || [];

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="d-flex pgc-shell">
      <a
        href="#pgc-main-content"
        className="visually-hidden-focusable position-absolute top-0 start-0 m-2 btn btn-primary btn-sm"
        style={{ zIndex: 1100 }}
      >
        Skip to main content
      </a>
      {/* Desktop persistent sidebar */}
      <aside className="pgc-sidebar d-none d-lg-flex flex-column p-3">
        <div className="mb-4 pb-2 border-bottom border-secondary">
          <div className="fw-bold fs-5 text-white">PG Connect</div>
          <small className="text-secondary">{role?.replace(/_/g, " ")}</small>
        </div>
        <div className="flex-grow-1">
          <SidebarNav items={navItems} unreadCount={unreadCount} />
        </div>
        <div className="pt-3 border-top border-secondary small text-secondary">
          <div className="text-white fw-medium text-truncate">{user?.full_name}</div>
          <div className="text-truncate">{user?.email}</div>
        </div>
      </aside>

      {/* Mobile offcanvas drawer */}
      {mobileMenuOpen ? (
        <>
          <div
            className="offcanvas-backdrop fade show d-lg-none"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div
            className="offcanvas offcanvas-start pgc-sidebar text-white d-lg-none show"
            tabIndex="-1"
            role="dialog"
            aria-label="Mobile Navigation"
            style={{ visibility: "visible" }}
          >
            <div className="offcanvas-header border-bottom border-secondary">
              <h5 className="offcanvas-title fw-bold">PG Connect</h5>
              <button
                type="button"
                className="btn-close btn-close-white"
                aria-label="Close navigation menu"
                onClick={() => setMobileMenuOpen(false)}
              />
            </div>
            <div className="offcanvas-body">
              <SidebarNav items={navItems} unreadCount={unreadCount} onNavigate={() => setMobileMenuOpen(false)} />
            </div>
          </div>
        </>
      ) : null}

      {/* Main content column */}
      <div className="flex-grow-1 d-flex flex-column pgc-main">
        <header className="navbar navbar-light bg-white border-bottom px-3 px-md-4 py-2">
          <div className="d-flex align-items-center gap-2">
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm d-lg-none"
              aria-label="Open navigation menu"
              onClick={() => setMobileMenuOpen(true)}
            >
              Menu
            </button>
            <span className="fw-semibold text-secondary small d-none d-sm-inline">
              Multi-Tenant PG Management
            </span>
          </div>
          <div className="d-flex align-items-center gap-3 ms-auto">
            <span className="small text-muted d-none d-md-inline">
              {user?.full_name} ({role})
            </span>
            <button type="button" className="btn btn-outline-danger btn-sm" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </header>

        <main id="pgc-main-content" className="flex-grow-1 p-3 p-md-4" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
