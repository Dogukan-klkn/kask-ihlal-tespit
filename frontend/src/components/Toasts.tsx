import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router';

export interface Toast {
  id: number;
  text: string;
  badge?: string;
  link?: string;
  tone?: 'info' | 'error';
}

const ToastContext = createContext<{ push: (t: Omit<Toast, 'id'>) => void }>({ push: () => {} });
const VISIBLE_MS = 8000;
const MAX = 5;
let seq = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const push = useCallback(
    (t: Omit<Toast, 'id'>) => {
      const id = ++seq;
      setToasts((list) => [{ ...t, id }, ...list].slice(0, MAX));
      setTimeout(() => dismiss(id), VISIBLE_MS);
    },
    [dismiss],
  );
  const value = useMemo(() => ({ push }), [push]);
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.tone === 'error' ? 'toast-error' : ''}`}>
            <div className="toast-body">
              {t.link ? <Link to={t.link} onClick={() => dismiss(t.id)}>{t.text}</Link> : t.text}
              {t.badge && <span className="badge badge-warn">{t.badge}</span>}
            </div>
            <button className="icon-btn" aria-label="Kapat" onClick={() => dismiss(t.id)}>×</button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToasts() {
  return useContext(ToastContext);
}
