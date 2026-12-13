import { createContext, useCallback, useContext, useState } from "react";

const ToastContext = createContext(null);

let toastSeq = 0;

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const removeToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const addToast = useCallback(
    ({ title, message, variant = "info", duration = 4500 }) => {
      const id = ++toastSeq;
      setToasts((prev) => [...prev, { id, title, message, variant }]);
      if (duration > 0) {
        setTimeout(() => removeToast(id), duration);
      }
    },
    [removeToast]
  );

  const showSuccess = useCallback(
    (message, title = "Success") => addToast({ title, message, variant: "success" }),
    [addToast]
  );

  const showError = useCallback(
    (message, title = "Error") => addToast({ title, message, variant: "danger", duration: 6000 }),
    [addToast]
  );

  const showInfo = useCallback(
    (message, title = "Info") => addToast({ title, message, variant: "info" }),
    [addToast]
  );

  return (
    <ToastContext.Provider value={{ addToast, showSuccess, showError, showInfo, removeToast }}>
      {children}
      <div
        className="toast-container position-fixed bottom-0 end-0 p-3 pgc-toast-container"
        aria-live="polite"
        aria-atomic="true"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            role="alert"
            className={`toast show align-items-center text-bg-${toast.variant} border-0 mb-2`}
          >
            <div className="d-flex">
              <div className="toast-body">
                {toast.title ? <strong className="me-2">{toast.title}:</strong> : null}
                <span>{toast.message}</span>
              </div>
              <button
                type="button"
                className="btn-close btn-close-white me-2 m-auto"
                aria-label="Close notification"
                onClick={() => removeToast(toast.id)}
              />
            </div>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return ctx;
}
