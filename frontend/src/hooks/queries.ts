import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { LiveCamera } from '../api/types';

/** Read-only camera list (decision 53), kept current by camera:status events. */
export function useLiveCameras() {
  return useQuery({ queryKey: ['cameras', 'live'], queryFn: () => api<LiveCamera[]>('/cameras/live') });
}

/** <input type="date"> value -> ISO instant at local start / end of that day. */
export function dayStart(d: string): string | undefined {
  return d ? new Date(`${d}T00:00:00`).toISOString() : undefined;
}
export function dayEnd(d: string): string | undefined {
  return d ? new Date(`${d}T23:59:59.999`).toISOString() : undefined;
}
export function today(): string {
  const n = new Date();
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`;
}
