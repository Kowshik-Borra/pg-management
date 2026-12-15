import { Suspense, lazy, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import LoadingSpinner from "./components/LoadingSpinner";
import ProtectedRoute from "./components/ProtectedRoute";
import { ForbiddenPage, NotFoundPage, UnauthorizedPage } from "./pages/ErrorPages";
import { PrivacyPolicyPage, TermsPage } from "./pages/LegalPages";
import {
  ActivateTenantPage,
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
  VerifyEmailPage,
} from "./pages/auth/AuthPages";
import HomePage from "./pages/public/HomePage";

const ExplorePGsPage = lazy(() => import("./pages/public/ExplorePGsPage"));
const PropertyDetailPage = lazy(() => import("./pages/public/PropertyDetailPage"));
const PublicFoodMenuPage = lazy(() => import("./pages/public/PublicFoodMenuPage"));
const PublicEnquiryPage = lazy(() => import("./pages/public/PublicEnquiryPage"));

const AdminDashboardPage = lazy(() =>
  import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminDashboardPage }))
);
const AdminOwnersPage = lazy(() =>
  import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminOwnersPage }))
);
const AdminPropertiesPage = lazy(() =>
  import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminPropertiesPage }))
);
const AdminUsersPage = lazy(() =>
  import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminUsersPage }))
);
const AdminAuditLogsPage = lazy(() =>
  import("./pages/admin/AdminPages").then((m) => ({ default: m.AdminAuditLogsPage }))
);

const OwnerDashboardPage = lazy(() => import("./pages/owner/OwnerDashboardPage"));
const OwnerPropertiesPage = lazy(() => import("./pages/owner/OwnerPropertiesPage"));
const OwnerListingPage = lazy(() => import("./pages/owner/OwnerListingPage"));
const OwnerFoodMenuPage = lazy(() => import("./pages/owner/OwnerFoodMenuPage"));
const OwnerInquiriesPage = lazy(() => import("./pages/owner/OwnerInquiriesPage"));
const OwnerStructurePage = lazy(() => import("./pages/owner/OwnerStructurePage"));
const OwnerTenantsPage = lazy(() => import("./pages/owner/OwnerTenantsPage"));
const OwnerBookingsPage = lazy(() => import("./pages/owner/OwnerBookingsPage"));
const OwnerStaysPage = lazy(() => import("./pages/owner/OwnerStaysPage"));
const OwnerRentPage = lazy(() => import("./pages/owner/OwnerRentPage"));
const OwnerDepositsPage = lazy(() => import("./pages/owner/OwnerDepositsPage"));
const OwnerExpensesPage = lazy(() => import("./pages/owner/OwnerExpensesPage"));
const OwnerComplaintsPage = lazy(() => import("./pages/owner/OwnerComplaintsPage"));
const OwnerReportsPage = lazy(() => import("./pages/owner/OwnerReportsPage"));
const OwnerProfilePage = lazy(() => import("./pages/owner/OwnerProfilePage"));
const NotificationsPage = lazy(() => import("./pages/common/NotificationsPage"));

const TenantDashboardPage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantDashboardPage }))
);
const TenantEnquiriesPage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantEnquiriesPage }))
);
const TenantAccommodationPage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantAccommodationPage }))
);
const TenantActiveStayPage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantActiveStayPage }))
);
const TenantRentReceiptsPage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantRentReceiptsPage }))
);
const TenantComplaintsPage = lazy(() => import("./pages/tenant/TenantComplaintsPage"));
const TenantProfilePage = lazy(() =>
  import("./pages/tenant/TenantPages").then((m) => ({ default: m.TenantProfilePage }))
);

const ROUTE_TITLES = [
  { prefix: "/pgs/", match: "/food-menu", title: "Weekly Food Menu | PG Connect" },
  { prefix: "/pgs/", match: "/enquire", title: "Booking Enquiry | PG Connect" },
  { prefix: "/pgs/", title: "Property Details | PG Connect" },
  { exact: "/pgs", title: "Explore PGs | PG Connect" },
  { exact: "/", title: "PG Connect | Find Paying Guest Accommodation" },
  { exact: "/login", title: "Sign In | PG Connect" },
  { exact: "/register", title: "Create Account | PG Connect" },
  { exact: "/forgot-password", title: "Forgot Password | PG Connect" },
  { exact: "/reset-password", title: "Reset Password | PG Connect" },
  { exact: "/verify-email", title: "Verify Email | PG Connect" },
  { exact: "/activate-tenant", title: "Activate Tenant Account | PG Connect" },
  { exact: "/privacy", title: "Privacy Policy | PG Connect" },
  { exact: "/terms", title: "Terms and Conditions | PG Connect" },
  { exact: "/notifications", title: "Notifications | PG Connect" },
  { prefix: "/admin", title: "Super Admin Portal | PG Connect" },
  { prefix: "/owner", title: "Owner Management Portal | PG Connect" },
  { prefix: "/tenant", title: "Tenant Portal | PG Connect" },
];

function RouteTitleUpdater() {
  const { pathname } = useLocation();
  useEffect(() => {
    const matched = ROUTE_TITLES.find((rule) => {
      if (rule.exact) return pathname === rule.exact;
      if (rule.prefix && rule.match) {
        return pathname.startsWith(rule.prefix) && pathname.endsWith(rule.match);
      }
      if (rule.prefix) return pathname.startsWith(rule.prefix);
      return false;
    });
    document.title = matched ? matched.title : "PG Connect | PG Discovery & Management";
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <>
      <RouteTitleUpdater />
      <Suspense fallback={<LoadingSpinner label="Loading page..." />}>
        <Routes>
        {/* Public Discovery Website */}
        <Route path="/" element={<HomePage />} />
        <Route path="/pgs" element={<ExplorePGsPage />} />
        <Route path="/pgs/:slug" element={<PropertyDetailPage />} />
        <Route path="/pgs/:slug/food-menu" element={<PublicFoodMenuPage />} />
        <Route path="/pgs/:slug/enquire" element={<PublicEnquiryPage />} />

        {/* Public Auth & Legal Routes */}
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/activate-tenant" element={<ActivateTenantPage />} />
        <Route path="/privacy" element={<PrivacyPolicyPage />} />
        <Route path="/terms" element={<TermsPage />} />

        {/* Error Pages */}
        <Route path="/401" element={<UnauthorizedPage />} />
        <Route path="/403" element={<ForbiddenPage />} />
        <Route path="/404" element={<NotFoundPage />} />

        {/* Super Admin Routes */}
        <Route element={<ProtectedRoute allowedRoles={["SUPER_ADMIN"]} />}>
          <Route element={<AppLayout />}>
            <Route path="/admin/dashboard" element={<AdminDashboardPage />} />
            <Route path="/admin/owners" element={<AdminOwnersPage />} />
            <Route path="/admin/properties" element={<AdminPropertiesPage />} />
            <Route path="/admin/users" element={<AdminUsersPage />} />
            <Route path="/admin/audit-logs" element={<AdminAuditLogsPage />} />
          </Route>
        </Route>

        {/* PG Owner Routes */}
        <Route element={<ProtectedRoute allowedRoles={["PG_OWNER"]} />}>
          <Route element={<AppLayout />}>
            <Route path="/owner/dashboard" element={<OwnerDashboardPage />} />
            <Route path="/owner/properties" element={<OwnerPropertiesPage />} />
            <Route path="/owner/listings" element={<OwnerListingPage />} />
            <Route path="/owner/food-menu" element={<OwnerFoodMenuPage />} />
            <Route path="/owner/inquiries" element={<OwnerInquiriesPage />} />
            <Route path="/owner/structure" element={<OwnerStructurePage />} />
            <Route path="/owner/tenants" element={<OwnerTenantsPage />} />
            <Route path="/owner/bookings" element={<OwnerBookingsPage />} />
            <Route path="/owner/stays" element={<OwnerStaysPage />} />
            <Route path="/owner/rent" element={<OwnerRentPage />} />
            <Route path="/owner/deposits" element={<OwnerDepositsPage />} />
            <Route path="/owner/expenses" element={<OwnerExpensesPage />} />
            <Route path="/owner/complaints" element={<OwnerComplaintsPage />} />
            <Route path="/owner/reports" element={<OwnerReportsPage />} />
            <Route path="/owner/profile" element={<OwnerProfilePage />} />
          </Route>
        </Route>

        {/* Tenant Routes */}
        <Route element={<ProtectedRoute allowedRoles={["TENANT"]} />}>
          <Route element={<AppLayout />}>
            <Route path="/tenant/dashboard" element={<TenantDashboardPage />} />
            <Route path="/tenant/enquiries" element={<TenantEnquiriesPage />} />
            <Route path="/tenant/accommodation" element={<TenantAccommodationPage />} />
            <Route path="/tenant/active-stay" element={<TenantActiveStayPage />} />
            <Route path="/tenant/rent" element={<TenantRentReceiptsPage />} />
            <Route path="/tenant/complaints" element={<TenantComplaintsPage />} />
            <Route path="/tenant/profile" element={<TenantProfilePage />} />
          </Route>
        </Route>

        {/* Shared Authenticated Notification Center */}
        <Route element={<ProtectedRoute allowedRoles={["SUPER_ADMIN", "PG_OWNER", "TENANT"]} />}>
          <Route element={<AppLayout />}>
            <Route path="/notifications" element={<NotificationsPage />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
    </>
  );
}
