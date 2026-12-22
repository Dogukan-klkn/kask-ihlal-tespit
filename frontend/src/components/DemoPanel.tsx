// "Canlı demoyu başlat" on the Live Monitor (decision 100). Hidden when the backend has no demo
// routes (DEMO_MODE off: 404). Admins get the button; everyone who watches live sees the status.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { api, ApiError } from '../api/client';
import { useUser } from '../auth/AuthContext';
import { can } from '../lib/access';
import { demoMessage, RESTART_CONFIRM, withReceipt, type DemoStatus, type DemoView } from '../lib/demo';
import { ErrorBox } from './ui';

export const DEMO_KEY = ['demo', 'status'] as const;

export function useDemoStatus() {
  return useQuery({
    queryKey: DEMO_KEY,
    queryFn: async (): Promise<DemoView | null> => {
      try {
        return withReceipt(await api<DemoStatus>('/demo/status'));
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null; // DEMO_MODE off
        throw e;
      }
    },
    retry: false,
  });
}

/** Re-render every half second while a run counts down; the time is read on every render. */
function useTick(active: boolean): number {
  const [, setTicks] = useState(0);
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setTicks((n) => n + 1), 500);
    return () => clearInterval(t);
  }, [active]);
  return Date.now();
}

export function ConfirmDialog({ text, onYes, onNo }: { text: string; onYes: () => void; onNo: () => void }) {
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && onNo();
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [onNo]);
  return (
    <div className="modal-backdrop" onClick={onNo}>
      <div className="modal card" role="dialog" aria-modal="true" aria-labelledby="confirm-text" onClick={(e) => e.stopPropagation()}>
        <p id="confirm-text">{text}</p>
        <div className="actions">
          <button onClick={onNo} autoFocus>Vazgeç</button>
          <button className="danger" onClick={onYes}>Yeniden başlat</button>
        </div>
      </div>
    </div>
  );
}

export function DemoPanel() {
  const user = useUser();
  const qc = useQueryClient();
  const status = useDemoStatus();
  const [confirming, setConfirming] = useState(false);
  const v = status.data;
  const now = useTick(Boolean(v?.running));
  const start = useMutation({
    mutationFn: () => api<DemoStatus>('/demo/start', { method: 'POST' }),
    onSuccess: (s) => qc.setQueryData(DEMO_KEY, withReceipt(s)),
  });

  if (status.isPending || !v) return null; // feature off, or still loading
  const admin = can.startDemo(user.role);
  const press = () => (v.running ? setConfirming(true) : start.mutate());

  return (
    <div className={`demo-panel card ${v.running ? 'running' : 'stopped'}`} data-testid="demo-panel">
      <div className="demo-row">
        <span className={`badge ${v.running ? 'badge-ok' : 'badge-bad'}`}>{v.running ? 'Çalışıyor' : 'Durdu'}</span>
        <span className="demo-message">{demoMessage(v, admin, now)}</span>
        {admin && (
          <button className="primary" disabled={start.isPending} onClick={press}>
            {start.isPending ? 'Başlatılıyor…' : 'Canlı demoyu başlat'}
          </button>
        )}
      </div>
      {v.running && <div className="muted small">Kamera: {v.cameras.join(', ')} · Tur {v.runId}</div>}
      <ErrorBox error={start.error} />
      {confirming && (
        <ConfirmDialog
          text={RESTART_CONFIRM}
          onNo={() => setConfirming(false)}
          onYes={() => {
            setConfirming(false);
            start.mutate();
          }}
        />
      )}
    </div>
  );
}
