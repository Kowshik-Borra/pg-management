import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData, unwrapEnvelope } from "../../api/client";
import ConfirmModal from "../../components/ConfirmModal";
import DataTable from "../../components/DataTable";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime } from "../../utils/formatters";

export function AdminDashboardPage() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/dashboard/admin")
      .then((res) => {
        if (active) setStats(unwrapData(res));
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load admin dashboard").message);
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

  const cards = [
    { label: "Total Owners", value: stats?.total_owners ?? 0 },
    { label: "Pending Owners", value: stats?.pending_owners ?? 0 },
    { label: "Approved Owners", value: stats?.approved_owners ?? 0 },
    { label: "Suspended Owners", value: stats?.suspended_owners ?? 0 },
    { label: "Active Properties", value: stats?.active_properties ?? 0 },
    { label: "Platform Tenants", value: stats?.platform_tenants ?? 0 },
    { label: "New Registrations (30d)", value: stats?.new_registrations_30d ?? 0 },
    { label: "Suspended Accounts", value: stats?.suspended_accounts ?? 0 },
  ];

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Super Admin Dashboard</h1>
      <div className="row g-3">
        {cards.map((c) => (
          <div key={c.label} className="col-6 col-md-3">
            <div className="card pgc-stat-card h-100">
              <div className="card-body">
                <div className="pgc-stat-label mb-1">{c.label}</div>
                <div className="pgc-stat-value">{c.value}</div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AdminOwnersPage() {
  const { showSuccess, showError } = useToast();
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [modalState, setModalState] = useState({ show: false, action: null, owner: null });
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadOwners = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiClient.get("/admin/owners", {
        params: {
          page,
          page_size: 10,
          approval_status: statusFilter || undefined,
        },
      });
      const env = unwrapEnvelope(res);
      setRows(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err, "Failed to load owners").message);
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => {
    loadOwners();
  }, [loadOwners]);

  async function handleConfirmAction() {
    if (!modalState.owner) return;
    setSubmitting(true);
    try {
      if (modalState.action === "activate") {
        await apiClient.post(`/admin/owners/${modalState.owner.id}/activate`, {});
        showSuccess(`Activated ${modalState.owner.business_name}`);
      } else {
        await apiClient.post(`/admin/owners/${modalState.owner.id}/suspend`, {
          reason: reason.trim() || null,
        });
        showSuccess(`Suspended ${modalState.owner.business_name}`);
      }
      setModalState({ show: false, action: null, owner: null });
      setReason("");
      await loadOwners();
    } catch (err) {
      showError(extractApiError(err, "Action failed").message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">PG Owners</h1>
        <select
          aria-label="Filter by approval status"
          className="form-select form-select-sm w-auto"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All Approval Statuses</option>
          <option value="PENDING">Pending</option>
          <option value="APPROVED">Approved</option>
          <option value="SUSPENDED">Suspended</option>
        </select>
      </div>

      {error ? <div className="alert alert-danger">{error}</div> : null}

      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        emptyTitle="No PG owners found"
        columns={[
          {
            key: "business_name",
            label: "Business",
            render: (r) => (
              <div>
                <div className="fw-semibold">{r.business_name}</div>
                <div className="small text-muted">
                  {r.full_name} ({r.email})
                </div>
              </div>
            ),
          },
          {
            key: "location",
            label: "Location",
            render: (r) => [r.city, r.state].filter(Boolean).join(", ") || "-",
          },
          {
            key: "approval_status",
            label: "Approval",
            render: (r) => <StatusBadge status={r.approval_status} />,
          },
          {
            key: "user_status",
            label: "Account",
            render: (r) => <StatusBadge status={r.user_status} />,
          },
          {
            key: "actions",
            label: "Actions",
            render: (r) => (
              <div className="d-flex gap-2">
                {r.approval_status !== "APPROVED" || r.user_status !== "ACTIVE" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-success"
                    onClick={() => setModalState({ show: true, action: "activate", owner: r })}
                  >
                    Approve / Activate
                  </button>
                ) : null}
                {r.user_status !== "SUSPENDED" ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-danger"
                    onClick={() => setModalState({ show: true, action: "suspend", owner: r })}
                  >
                    Suspend
                  </button>
                ) : null}
              </div>
            ),
          },
        ]}
      />

      <ConfirmModal
        show={modalState.show}
        title={modalState.action === "activate" ? "Activate PG Owner" : "Suspend PG Owner"}
        message={
          modalState.action === "activate"
            ? `Approve and activate ${modalState.owner?.business_name}?`
            : `Suspend ${modalState.owner?.business_name}? Their active logins will be blocked.`
        }
        confirmLabel={modalState.action === "activate" ? "Activate" : "Suspend"}
        confirmVariant={modalState.action === "activate" ? "success" : "danger"}
        submitting={submitting}
        onConfirm={handleConfirmAction}
        onCancel={() => {
          setModalState({ show: false, action: null, owner: null });
          setReason("");
        }}
      >
        {modalState.action === "suspend" ? (
          <FormField
            name="reason"
            label="Suspension Reason (optional)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        ) : null}
      </ConfirmModal>
    </div>
  );
}

export function AdminPropertiesPage() {
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/admin/properties", { params: { page, page_size: 10 } })
      .then((res) => {
        if (!active) return;
        const env = unwrapEnvelope(res);
        setRows(env.data || []);
        setMeta(env.meta || null);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load properties").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page]);

  return (
    <div>
      <h1 className="h4 fw-bold mb-3">Platform Properties</h1>
      {error ? <div className="alert alert-danger">{error}</div> : null}
      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        columns={[
          { key: "name", label: "Property" },
          { key: "business_name", label: "Owner Business" },
          { key: "property_type", label: "Type" },
          {
            key: "location",
            label: "City / State",
            render: (r) => [r.city, r.state].filter(Boolean).join(", ") || "-",
          },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "created_at", label: "Created", render: (r) => formatDateTime(r.created_at) },
        ]}
      />
    </div>
  );
}

export function AdminUsersPage() {
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [roleFilter, setRoleFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/admin/users", {
        params: { page, page_size: 10, role: roleFilter || undefined },
      })
      .then((res) => {
        if (!active) return;
        const env = unwrapEnvelope(res);
        setRows(env.data || []);
        setMeta(env.meta || null);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load users").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, roleFilter]);

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Platform Users</h1>
        <select
          aria-label="Filter by role"
          className="form-select form-select-sm w-auto"
          value={roleFilter}
          onChange={(e) => {
            setRoleFilter(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All Roles</option>
          <option value="SUPER_ADMIN">Super Admin</option>
          <option value="PG_OWNER">PG Owner</option>
          <option value="TENANT">Tenant</option>
        </select>
      </div>
      {error ? <div className="alert alert-danger">{error}</div> : null}
      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        columns={[
          { key: "full_name", label: "Name" },
          { key: "email", label: "Email" },
          { key: "role", label: "Role", render: (r) => <StatusBadge status={r.role} /> },
          { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          { key: "last_login_at", label: "Last Login", render: (r) => formatDateTime(r.last_login_at) },
        ]}
      />
    </div>
  );
}

export function AdminAuditLogsPage() {
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState(null);
  const [page, setPage] = useState(1);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiClient
      .get("/admin/audit-logs", {
        params: { page, page_size: 15, action: actionFilter.trim() || undefined },
      })
      .then((res) => {
        if (!active) return;
        const env = unwrapEnvelope(res);
        setRows(env.data || []);
        setMeta(env.meta || null);
      })
      .catch((err) => {
        if (active) setError(extractApiError(err, "Failed to load audit logs").message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, actionFilter]);

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Audit Logs</h1>
        <input
          type="search"
          aria-label="Filter by action"
          className="form-control form-control-sm w-auto"
          placeholder="Filter action..."
          value={actionFilter}
          onChange={(e) => {
            setActionFilter(e.target.value);
            setPage(1);
          }}
        />
      </div>
      {error ? <div className="alert alert-danger">{error}</div> : null}
      <DataTable
        loading={loading}
        rows={rows}
        meta={meta}
        onPageChange={setPage}
        columns={[
          { key: "created_at", label: "Timestamp", render: (r) => formatDateTime(r.created_at) },
          { key: "action", label: "Action" },
          { key: "entity_type", label: "Entity" },
          { key: "actor_role", label: "Actor Role" },
          { key: "ip_address", label: "IP", render: (r) => r.ip_address || "-" },
        ]}
      />
    </div>
  );
}
