const STATUS_VARIANT_MAP = {
  ACTIVE: "success",
  APPROVED: "success",
  CONFIRMED: "primary",
  PAID: "success",
  AVAILABLE: "success",
  OCCUPIED: "primary",
  RESERVED: "warning",
  PENDING: "warning",
  PARTIAL: "info",
  OVERDUE: "danger",
  SUSPENDED: "danger",
  CANCELLED: "secondary",
  VOIDED: "secondary",
  ARCHIVED: "secondary",
  CLOSED: "secondary",
  CHECKED_OUT: "secondary",
  DRAFT: "secondary",
  NEW: "info",
  CONTACTED: "warning",
  CONVERTED: "success",
  WITHDRAWN: "secondary",
  VERIFIED: "success",
  UNVERIFIED: "warning",
  OPEN: "danger",
  IN_PROGRESS: "warning",
  RESOLVED: "success",
  REOPENED: "info",
  MAINTENANCE: "danger",
  REJECTED: "danger",
};

export default function StatusBadge({ status }) {
  const key = String(status || "UNKNOWN").toUpperCase();
  const variant = STATUS_VARIANT_MAP[key] || "secondary";
  const textClass = variant === "warning" || variant === "info" ? "text-dark" : "";
  return (
    <span className={`pgc-badge text-bg-${variant} ${textClass}`}>
      {key.replace(/_/g, " ")}
    </span>
  );
}
