import { formatPlate } from './plate';

export interface ViolationSummary {
  id: string;
  cameraId: string;
  occurredAt: string;
  plateText: string | null;
  plateStatus: 'READ' | 'UNREADABLE' | 'NO_PLATE';
  riderCount: number;
  violatorCount: number;
  reviewStatus: string;
  thumbnailUrl: string | null;
}

export const PLATE_STATUS_LABEL: Record<string, string> = { READ: 'Okundu', UNREADABLE: 'Okunamadı', NO_PLATE: 'Plaka yok' };
export const REVIEW_STATUS_LABEL: Record<string, string> = { NONE: '—', PENDING: 'Bekliyor', CONFIRMED: 'Onaylandı', REJECTED: 'Reddedildi' };

/** Plate as shown in lists and toasts; unread plates are named, never guessed (7.6). */
export function plateLabel(v: Pick<ViolationSummary, 'plateText' | 'plateStatus'>): string {
  if (v.plateText) return formatPlate(v.plateText);
  return PLATE_STATUS_LABEL[v.plateStatus] ?? v.plateStatus;
}

/** 11.2 example: "CAM-01 · 2 kişi, 1 kasksız · 34 ABC 12". */
export function toastText(v: ViolationSummary): string {
  return `${v.cameraId} · ${v.riderCount} kişi, ${v.violatorCount} kasksız · ${plateLabel(v)}`;
}

export function needsManualReview(v: Pick<ViolationSummary, 'plateStatus'>): boolean {
  return v.plateStatus !== 'READ';
}

const DATE_TIME = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'short', timeStyle: 'medium' });
export function formatDateTime(iso: string | null | undefined): string {
  return iso ? DATE_TIME.format(new Date(iso)) : '—';
}

export function formatPercent(ratio: number | null | undefined): string {
  return ratio === null || ratio === undefined ? '—' : `%${(ratio * 100).toFixed(1)}`;
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
