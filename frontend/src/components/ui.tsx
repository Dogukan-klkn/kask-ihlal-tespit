import type { ReactNode } from 'react';
import { PLATE_STATUS_LABEL, REVIEW_STATUS_LABEL, needsManualReview, plateLabel } from '../lib/format';

export function Plate({ text, status }: { text: string | null; status: 'READ' | 'UNREADABLE' | 'NO_PLATE' }) {
  return text ? <span className="plate">{plateLabel({ plateText: text, plateStatus: status })}</span> : <span className="muted">{PLATE_STATUS_LABEL[status]}</span>;
}

export function ManualReviewBadge({ plateStatus }: { plateStatus: 'READ' | 'UNREADABLE' | 'NO_PLATE' }) {
  return needsManualReview({ plateStatus }) ? <span className="badge badge-warn">Manuel inceleme gerekli</span> : null;
}

export function ReviewStatus({ status }: { status: string }) {
  const tone = status === 'CONFIRMED' ? 'badge-ok' : status === 'REJECTED' ? 'badge-bad' : status === 'PENDING' ? 'badge-warn' : '';
  return status === 'NONE' ? <span className="muted">—</span> : <span className={`badge ${tone}`}>{REVIEW_STATUS_LABEL[status] ?? status}</span>;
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
