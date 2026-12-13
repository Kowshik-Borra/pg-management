import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import LoadingSpinner from "./components/LoadingSpinner";
import ProtectedRoute from "./components/ProtectedRoute";
import { defaultRouteForRole, useAuth } from "./context/AuthContext";
import { ForbiddenPage, NotFoundPage, UnauthorizedPage } from "./pages/ErrorPages";
import {
  AdminAuditLogsPage,
  AdminDashboardPage,
  AdminOwnersPage,
  AdminPropertiesPage,
  AdminUsersPage,
} from "./pages/admin/AdminPages";
import {
  ActivateTenantPage,
  ForgotPasswordPage,
  LoginPage,
  RegisterOwnerPage,
  ResetPasswordPage,
} from "./pages/auth/AuthPages";
import OwnerBookingsPage from "./pages/owner/OwnerBookingsPage";
import OwnerDashboardPage from "./pages/owner/OwnerDashboardPage";
import OwnerDepositsPage from "./pages/owner/OwnerDepositsPage";
import OwnerExpensesPage from "./pages/owner/OwnerExpensesPage";
import OwnerProfilePage from "./pages/owner/OwnerProfilePage";
import OwnerPropertiesPage from "./pages/owner/OwnerPropertiesPage";
import OwnerRentPage from "./pages/owner/OwnerRentPage";
import OwnerReportsPage from "./pages/owner/OwnerReportsPage";
import OwnerStaysPage from "./pages/owner/OwnerStaysPage";
import OwnerStructurePage from "./pages/owner/OwnerStructurePage";
import OwnerTenantsPage from "./pages/owner/OwnerTenantsPage";
import {
  TenantAccommodationPage,
  TenantActiveStayPage,
  TenantDashboardPage,
  TenantProfilePage,
  TenantRentReceiptsPage,
} from "./pages/tenant/TenantPages";

function HomeRedirect() {
  const { user, role, loading } = useAuth();
  if (loading) return <LoadingSpinner />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={defaultRouteForRole(role)} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />

      {/* Public Auth Routes */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterOwnerPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/activate-tenant" element={<ActivateTenantPage />} />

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
          <Route path="/owner/structure" element={<OwnerStructurePage />} />
          <Route path="/owner/tenants" element={<OwnerTenantsPage />} />
          <Route path="/owner/bookings" element={<OwnerBookingsPage />} />
          <Route path="/owner/stays" element={<OwnerStaysPage />} />
          <Route path="/owner/rent" element={<OwnerRentPage />} />
          <Route path="/owner/deposits" element={<OwnerDepositsPage />} />
          <Route path="/owner/expenses" element={<OwnerExpensesPage />} />
          <Route path="/owner/reports" element={<OwnerReportsPage />} />
          <Route path="/owner/profile" element={<OwnerProfilePage />} />
        </Route>
      </Route>

      {/* Tenant Routes */}
      <Route element={<ProtectedRoute allowedRoles={["TENANT"]} />}>
        <Route element={<AppLayout />}>
          <Route path="/tenant/dashboard" element={<TenantDashboardPage />} />
          <Route path="/tenant/accommodation" element={<TenantAccommodationPage />} />
          <Route path="/tenant/active-stay" element={<TenantActiveStayPage />} />
          <Route path="/tenant/rent" element={<TenantRentReceiptsPage />} />
          <Route path="/tenant/profile" element={<TenantProfilePage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
