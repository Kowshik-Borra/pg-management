import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapEnvelope } from "../../api/client";
import EmptyState from "../../components/EmptyState";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatDateTime } from "../../utils/formatters";

export default function NotificationsPage() {
  const [items, setItems] = useState([]);
  const [meta, setMeta] = useState(null);
  const [filterRead, setFilterRead] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [markingAll, setMarkingAll] = useState(false);
  const { showSuccess, showError } = useToast();

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = { page: 1, page_size: 50 };
      if (filterRead === "unread") params.is_read = false;
      if (filterRead === "read") params.is_read = true;
      const res = await apiClient.get("/notifications", { params });
      const env = unwrapEnvelope(res);
      setItems(env.data || []);
      setMeta(env.meta || null);
    } catch (err) {
      setError(extractApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, [filterRead]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (id) => {
    setBusyId(id);
    try {
      await apiClient.patch(`/notifications/${id}/read`);
      showSuccess("Notification marked as read.");
      await loadNotifications();
      window.dispatchEvent(new CustomEvent("pgc:notifications-updated"));
    } catch (err) {
      showError(extractApiError(err).message);
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkAllRead = async () => {
    setMarkingAll(true);
    try {
      const res = await apiClient.post("/notifications/read-all");
      const updated = res.data?.data?.updated_count ?? 0;
      showSuccess(`Marked ${updated} notification(s) as read.`);
      await loadNotifications();
      window.dispatchEvent(new CustomEvent("pgc:notifications-updated"));
    } catch (err) {
      showError(extractApiError(err).message);
    } finally {
      setMarkingAll(false);
    }
  };

  const hasUnread = items.some((item) => !item.is_read);

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <div>
          <h1 className="h4 fw-bold mb-1">Notifications</h1>
          <p className="text-muted small mb-0">
            Updates on your enquiries, bookings, invoices, payments, and complaints.
          </p>
        </div>
        <div className="d-flex align-items-center gap-2">
          <select
            className="form-select form-select-sm"
            aria-label="Filter notifications"
            value={filterRead}
            onChange={(e) => setFilterRead(e.target.value)}
            style={{ width: "auto" }}
          >
            <option value="all">All</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
          </select>
          <button
            type="button"
            className="btn btn-outline-primary btn-sm"
            disabled={markingAll || !hasUnread}
            onClick={handleMarkAllRead}
          >
            {markingAll ? "Updating..." : "Mark All Read"}
          </button>
        </div>
      </div>

      {error ? <div className="alert alert-danger small">{error}</div> : null}

      {loading ? (
        <LoadingSpinner label="Loading notifications..." />
      ) : items.length === 0 ? (
        <EmptyState
          title="No notifications yet"
          description="You are all caught up. Important account and property updates will appear here."
        />
      ) : (
        <div className="d-flex flex-column gap-2">
          {items.map((item) => (
            <div
              key={item.id}
              className={`card pgc-stat-card ${!item.is_read ? "border-warning" : ""}`}
            >
              <div className="card-body d-flex flex-wrap justify-content-between align-items-start gap-3">
                <div>
                  <div className="d-flex align-items-center gap-2 mb-1 flex-wrap">
                    <StatusBadge status={item.is_read ? "CLOSED" : "NEW"} />
                    <span className="small text-muted">{item.notification_type.replace(/_/g, " ")}</span>
                    <span className="small text-muted">{formatDateTime(item.created_at)}</span>
                  </div>
                  <h2 className="h6 fw-semibold mb-1">{item.title}</h2>
                  <p className="small text-muted mb-0">{item.message}</p>
                </div>
                {!item.is_read ? (
                  <button
                    type="button"
                    className="btn btn-sm btn-outline-primary"
                    disabled={busyId === item.id}
                    onClick={() => handleMarkRead(item.id)}
                  >
                    {busyId === item.id ? "Saving..." : "Mark Read"}
                  </button>
                ) : (
                  <span className="small text-muted">Read {formatDateTime(item.read_at)}</span>
                )}
              </div>
            </div>
          ))}
          {meta ? (
            <div className="small text-muted mt-1">Showing {items.length} of {meta.total_items} notifications</div>
          ) : null}
        </div>
      )}
    </div>
  );
}
