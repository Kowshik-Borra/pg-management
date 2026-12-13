import EmptyState from "./EmptyState";
import LoadingSpinner from "./LoadingSpinner";

export default function DataTable({
  columns,
  rows,
  rowKey = "id",
  loading = false,
  emptyTitle = "No records found",
  emptyDescription = "Adjust filters or create a new record.",
  meta = null,
  onPageChange = null,
}) {
  if (loading) {
    return <LoadingSpinner />;
  }

  if (!rows || rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }

  const page = meta?.page || 1;
  const totalPages = meta?.total_pages || 1;
  const totalItems = meta?.total_items ?? rows.length;

  return (
    <div className="card pgc-stat-card">
      <div className="table-responsive">
        <table className="table table-hover align-middle mb-0">
          <thead className="table-light">
            <tr>
              {columns.map((col) => (
                <th key={col.key} scope="col" className={col.headerClassName || ""}>
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, idx) => {
              const key = typeof rowKey === "function" ? rowKey(row, idx) : row[rowKey] ?? idx;
              return (
                <tr key={key}>
                  {columns.map((col) => (
                    <td key={col.key} className={col.cellClassName || ""}>
                      {col.render ? col.render(row) : row[col.key] ?? "-"}
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {meta && onPageChange ? (
        <div className="card-footer bg-white d-flex flex-wrap justify-content-between align-items-center gap-2">
          <small className="text-muted">
            Page {page} of {Math.max(totalPages, 1)} ({totalItems} total)
          </small>
          <div className="btn-group btn-group-sm" role="group" aria-label="Pagination">
            <button
              type="button"
              className="btn btn-outline-secondary"
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn btn-outline-secondary"
              disabled={page >= totalPages}
              onClick={() => onPageChange(page + 1)}
            >
              Next
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
