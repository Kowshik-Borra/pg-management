import { useEffect, useRef } from "react";

export default function ConfirmModal({
  show,
  title = "Confirm Action",
  message = "Are you sure you want to continue?",
  confirmLabel = "Confirm",
  confirmVariant = "danger",
  submitting = false,
  children = null,
  onConfirm,
  onCancel,
}) {
  const cancelBtnRef = useRef(null);

  useEffect(() => {
    if (!show) return undefined;
    cancelBtnRef.current?.focus();
    const onKeyDown = (e) => {
      if (e.key === "Escape" && !submitting) {
        onCancel?.();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [show, submitting, onCancel]);

  if (!show) return null;

  return (
    <>
      <div className="modal-backdrop fade show" />
      <div
        className="modal fade show d-block"
        tabIndex="-1"
        role="dialog"
        aria-modal="true"
        aria-labelledby="pgc-confirm-modal-title"
      >
        <div className="modal-dialog modal-dialog-centered">
          <div className="modal-content shadow">
            <div className="modal-header">
              <h5 className="modal-title" id="pgc-confirm-modal-title">
                {title}
              </h5>
              <button
                type="button"
                className="btn-close"
                aria-label="Close"
                disabled={submitting}
                onClick={onCancel}
              />
            </div>
            <div className="modal-body">
              <p className="mb-2">{message}</p>
              {children}
            </div>
            <div className="modal-footer">
              <button
                ref={cancelBtnRef}
                type="button"
                className="btn btn-outline-secondary"
                disabled={submitting}
                onClick={onCancel}
              >
                Cancel
              </button>
              <button
                type="button"
                className={`btn btn-${confirmVariant}`}
                disabled={submitting}
                onClick={onConfirm}
              >
                {submitting ? "Please wait..." : confirmLabel}
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
