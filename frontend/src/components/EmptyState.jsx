export default function EmptyState({
  title = "No records found",
  description = "There is nothing to display here yet.",
  action = null,
}) {
  return (
    <div className="card pgc-stat-card text-center py-5 px-3">
      <div className="card-body">
        <h6 className="fw-semibold text-dark mb-1">{title}</h6>
        <p className="text-muted small mb-3">{description}</p>
        {action}
      </div>
    </div>
  );
}
