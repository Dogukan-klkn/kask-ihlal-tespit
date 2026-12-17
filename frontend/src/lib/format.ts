import { formatPlate } from './plate';

export interface ViolationSummary {
  id: string;
  cameraId: string;
  occurredAt: string;
  /** OCR suggestion (READ only); never final on its own (decision 74). */
  plateText: string | null;
  plateStatus: 'READ' | 'UNREADABLE' | 'NO_PLATE';
  /** Plate an officer confirmed; absent on live events of new violations. */
  confirmedPlate?: string | null;
  riderCount: number;
  violatorCount: number;
  reviewStatus: string;
  thumbnailUrl: string | null;
}

export const PLATE_STATUS_LABEL: Record<string, string> = { READ: 'Okundu', UNREADABLE: 'Okunamadı', NO_PLATE: 'Plaka yok' };
export const REVIEW_STATUS_LABEL: Record<string, string> = {
  NONE: 'Bekliyor', PENDING: 'Bekliyor', CONFIRMED: 'Onaylandı', REJECTED: 'Reddedildi', PLATE_UNIDENTIFIED: 'Plaka tespit edilemedi',
};
export const SUGGESTION_LABEL = 'OCR önerisi';
export const PLATE_SOURCE_LABEL: Record<string, string> = {
  OCR_ACCEPTED: 'OCR önerisi onaylandı', OFFICER_CORRECTED: 'Görevli düzeltti', OFFICER_ENTERED: 'Görevli girdi',
};

type PlateFields = Pick<ViolationSummary, 'plateText' | 'plateStatus' | 'confirmedPlate'>;

/**
 * Which plate to show (decision 81): the officer-confirmed plate, else the OCR suggestion marked
 * as such, else the plate status. Unread plates are named, never guessed (7.6).
 */
export function plateView(v: PlateFields): { kind: 'confirmed' | 'suggestion' | 'none'; text: string } {
  if (v.confirmedPlate) return { kind: 'confirmed', text: formatPlate(v.confirmedPlate) };
  if (v.plateText && v.plateStatus === 'READ') return { kind: 'suggestion', text: formatPlate(v.plateText) };
  return { kind: 'none', text: PLATE_STATUS_LABEL[v.plateStatus] ?? v.plateStatus };
}

/** Plate as plain text (toasts): a suggestion is labelled so it is never read as final. */
export function plateLabel(v: PlateFields): string {
  const p = plateView(v);
  return p.kind === 'suggestion' ? `${SUGGESTION_LABEL}: ${p.text}` : p.text;
}

/** 11.2 example: "CAM-01 · 2 kişi, 1 kasksız · OCR önerisi: 34 ABC 12". */
export function toastText(v: ViolationSummary): string {
  return `${v.cameraId} · ${v.riderCount} kişi, ${v.violatorCount} kasksız · ${plateLabel(v)}`;
}

/** Every violation waits for an officer until reviewed (decision 74). */
export function needsManualReview(v: Pick<ViolationSummary, 'reviewStatus'>): boolean {
  return v.reviewStatus === 'PENDING' || v.reviewStatus === 'NONE';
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
