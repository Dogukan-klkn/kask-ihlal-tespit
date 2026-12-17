import type { ReactNode } from 'react';
import { REVIEW_STATUS_LABEL, SUGGESTION_LABEL, needsManualReview, plateView, type ViolationSummary } from '../lib/format';

/** Confirmed plate, or the OCR suggestion visibly marked as unconfirmed (decision 81). */
export function Plate({ v }: { v: Pick<ViolationSummary, 'plateText' | 'plateStatus' | 'confirmedPlate'> }) {
  const p = plateView(v);
  if (p.kind === 'confirmed') return <span className="plate">{p.text}</span>;
  if (p.kind === 'suggestion') {
    return <span className="plate-suggestion" title="Görevli onayı bekleyen OCR önerisi"><span className="plate plate-unconfirmed">{p.text}</span> <span className="small muted">{SUGGESTION_LABEL}</span></span>;
  }
  return <span className="muted">{p.text}</span>;
}

export function ManualReviewBadge({ reviewStatus }: { reviewStatus: string }) {
  return needsManualReview({ reviewStatus }) ? <span className="badge badge-warn">Manuel inceleme gerekli</span> : null;
}

export function ReviewStatus({ status }: { status: string }) {
  const tone = status === 'CONFIRMED' ? 'badge-ok' : status === 'REJECTED' ? 'badge-bad' : status === 'PLATE_UNIDENTIFIED' ? '' : 'badge-warn';
  return <span className={`badge ${tone}`}>{REVIEW_STATUS_LABEL[status] ?? status}</span>;
}

export function CameraStatus({ status }: { status: string }) {
  return <span className={`badge ${status === 'ONLINE' ? 'badge-ok' : 'badge-bad'}`}>{status === 'ONLINE' ? 'Çevrimiçi' : 'Çevrimdışı'}</span>;
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="error-box">{error instanceof Error ? error.message : String(error)}</div>;
}

export function Loading() {
  return <div className="muted">Yükleniyor…</div>;
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="pagination">
      <button disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Önceki</button>
      <span>
        Sayfa {page} / {pages} · {total} kayıt
      </span>
      <button disabled={page >= pages} onClick={() => onPage(page + 1)}>Sonraki ›</button>
    </div>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
