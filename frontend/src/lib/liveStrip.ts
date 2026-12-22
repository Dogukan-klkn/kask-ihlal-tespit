// Live monitor strip (11.1, decision 101): review categories and in-place updates from
// violation:updated, so a decision made on any panel shows on every open strip.
import type { ViolationSummary } from './format';

export type StripCategory = 'PENDING' | 'CONFIRMED' | 'PLATE_UNIDENTIFIED' | 'REJECTED';

export const STRIP_CATEGORIES: { id: StripCategory; label: string }[] = [
  { id: 'PENDING', label: 'Bekleyen' },
  { id: 'CONFIRMED', label: 'Onaylanan' },
  { id: 'PLATE_UNIDENTIFIED', label: 'Plaka tespit edilemedi' },
  { id: 'REJECTED', label: 'Reddedilen' },
];

export const DEFAULT_CATEGORY: StripCategory = 'PENDING';

export function isStripCategory(v: unknown): v is StripCategory {
  return STRIP_CATEGORIES.some((c) => c.id === v);
}

/** NONE and PENDING (and anything unknown) wait for a decision. */
export function stripCategory(reviewStatus: string): StripCategory {
  return reviewStatus === 'CONFIRMED' || reviewStatus === 'PLATE_UNIDENTIFIED' || reviewStatus === 'REJECTED'
    ? reviewStatus
    : 'PENDING';
}

export function countByCategory(list: ViolationSummary[]): Record<StripCategory, number> {
  const out: Record<StripCategory, number> = { PENDING: 0, CONFIRMED: 0, PLATE_UNIDENTIFIED: 0, REJECTED: 0 };
  for (const v of list) out[stripCategory(v.reviewStatus)]++;
  return out;
}

export interface ViolationUpdate {
  id: string;
  deleted?: boolean;
  reviewStatus?: string;
  plateText?: string | null;
  confirmedPlate?: string | null;
}

/** Applies a violation:updated payload; a deleted violation leaves the strip. Unknown ids change nothing. */
export function applyUpdate(list: ViolationSummary[], u: ViolationUpdate): ViolationSummary[] {
  if (!list.some((v) => v.id === u.id)) return list;
  if (u.deleted) return list.filter((v) => v.id !== u.id);
  return list.map((v) =>
    v.id !== u.id
      ? v
      : {
          ...v,
          ...(u.reviewStatus !== undefined && { reviewStatus: u.reviewStatus }),
          ...(u.plateText !== undefined && { plateText: u.plateText }),
          ...(u.confirmedPlate !== undefined && { confirmedPlate: u.confirmedPlate }),
        },
  );
}
