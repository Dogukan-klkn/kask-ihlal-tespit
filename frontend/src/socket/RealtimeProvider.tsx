// Socket.IO events (PROJE.md 9.4, 11.2): toast on violation:new, refresh open lists, live camera status.
import { useQueryClient } from '@tanstack/react-query';
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { io, type Socket } from 'socket.io-client';
import { tokenStore } from '../api/client';
import type { LiveCamera } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { useToasts } from '../components/Toasts';
import { can } from '../lib/access';
import { withReceipt, type DemoStatus } from '../lib/demo';
import { applyUpdate, type ViolationUpdate } from '../lib/liveStrip';
import { needsManualReview, toastText, type ViolationSummary } from '../lib/format';

interface RealtimeState {
  connected: boolean;
  /** Newest first, kept for the live monitor's strip. */
  recent: ViolationSummary[];
}

const RealtimeContext = createContext<RealtimeState>({ connected: false, recent: [] });
// Room for every review category tab of the strip (decision 101).
const RECENT_MAX = 50;

export function RealtimeProvider({ wsUrl, children }: { wsUrl: string; children: ReactNode }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const { push } = useToasts();
  const [connected, setConnected] = useState(false);
  const [recent, setRecent] = useState<ViolationSummary[]>([]);

  useEffect(() => {
    // Auditors are refused by the gateway (live events carry plates); do not even try.
    if (!user || !can.watchLive(user.role)) return;
    const socket: Socket = io(wsUrl, { auth: { token: tokenStore.get() }, transports: ['websocket'] });
    socket.on('connect', () => setConnected(true));
    socket.on('disconnect', () => setConnected(false));
    socket.on('violation:new', (v: ViolationSummary) => {
      setRecent((r) => [v, ...r.filter((x) => x.id !== v.id)].slice(0, RECENT_MAX));
      push({ text: toastText(v), badge: needsManualReview(v) ? 'Manuel inceleme gerekli' : undefined, link: `/violations/${v.id}` });
      void qc.invalidateQueries({ queryKey: ['violations'] });
      void qc.invalidateQueries({ queryKey: ['search'] });
      void qc.invalidateQueries({ queryKey: ['stats'] });
    });
    socket.on('violation:updated', (p: ViolationUpdate) => {
      // Review decisions and deletions show on the live strip at once, on every panel (decision 101).
      setRecent((r) => applyUpdate(r, p));
      void qc.invalidateQueries({ queryKey: ['violations'] });
      void qc.invalidateQueries({ queryKey: ['violation', p.id] });
      void qc.invalidateQueries({ queryKey: ['stats'] });
    });
    // Live demo (decision 100): status on every panel; a reset removes the previous run everywhere,
    // filtered lists included (they are refetched; soft deleted violations are never listed).
    socket.on('demo:status', (s: DemoStatus) => qc.setQueryData(['demo', 'status'], withReceipt(s)));
    socket.on('demo:reset', () => {
      setRecent([]);
      void qc.invalidateQueries({ queryKey: ['violations'] });
      void qc.invalidateQueries({ queryKey: ['violation'] });
      void qc.invalidateQueries({ queryKey: ['search'] });
      void qc.invalidateQueries({ queryKey: ['stats'] });
    });
    socket.on('camera:status', (p: { cameraId: string; status: string; lastSeenAt: string | null }) => {
      qc.setQueryData<LiveCamera[]>(['cameras', 'live'], (list) =>
        list?.map((c) => (c.id === p.cameraId ? { ...c, status: p.status, lastSeenAt: p.lastSeenAt ?? c.lastSeenAt } : c)),
      );
    });
    return () => {
      socket.close();
      setConnected(false);
    };
  }, [user, wsUrl, qc, push]);

  return <RealtimeContext.Provider value={{ connected, recent }}>{children}</RealtimeContext.Provider>;
}

export function useRealtime(): RealtimeState {
  return useContext(RealtimeContext);
}
