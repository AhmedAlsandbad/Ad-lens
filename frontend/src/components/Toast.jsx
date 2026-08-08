import { createContext, useCallback, useContext, useMemo, useState } from "react";

const ToastContext = createContext(() => {});

export function useToast() {
  return useContext(ToastContext);
}

const TONE = {
  info: "border-border text-text-primary",
  success: "border-green/40 text-green",
  error: "border-danger/50 text-danger",
};

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismiss = useCallback((id) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const push = useCallback(
    (message, tone = "info", ttl = 6000) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((current) => [...current, { id, message, tone }]);
      if (ttl) setTimeout(() => dismiss(id), ttl);
      return id;
    },
    [dismiss],
  );

  const value = useMemo(() => Object.assign(push, { dismiss }), [push, dismiss]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        className="no-print pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
        role="status"
        aria-live="polite"
      >
        {toasts.map((toast) => (
          <button
            key={toast.id}
            type="button"
            onClick={() => dismiss(toast.id)}
            className={`pointer-events-auto animate-fade-in rounded-md border bg-surface px-4 py-3
              text-start text-sm shadow-lg shadow-black/40 ${TONE[toast.tone] || TONE.info}`}
          >
            <span dir="auto" className="block">
              {toast.message}
            </span>
          </button>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
