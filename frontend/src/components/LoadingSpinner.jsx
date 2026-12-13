export default function LoadingSpinner({ label = "Loading..." }) {
  return (
    <div className="d-flex align-items-center justify-content-center py-5 text-muted" role="status">
      <div className="spinner-border spinner-border-sm me-2" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
