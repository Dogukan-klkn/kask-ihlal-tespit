// İhlal Detayı (11.1, FR-26, FR-27, FR-31) with the officer review (decisions 74, 79-81).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import type { EvidenceFile, ReviewDecision, VerifyResult, ViolationDetail } from '../api/types';
import { useUser } from '../auth/AuthContext';
import { EvidenceImage, EvidenceVideo } from '../components/Evidence';
import { useToasts } from '../components/Toasts';
import { ErrorBox, Field, Loading, ManualReviewBadge, Plate, ReviewStatus } from '../components/ui';
import { can } from '../lib/access';
import { formatBytes, formatDateTime, needsManualReview, PLATE_SOURCE_LABEL, PLATE_STATUS_LABEL, REVIEW_STATUS_LABEL } from '../lib/format';
import { formatPlate, isValidPlate, normalizePlate } from '../lib/plate';

const KIND_LABEL: Record<string, string> = { ORIGINAL: 'Orijinal', ANNOTATED: 'Analiz', PLATE: 'Plaka kırpması', CLIP: 'Video', MANIFEST: 'Manifest' };

export function ViolationDetailPage() {
  const { id = '' } = useParams();
  const user = useUser();
  const query = useQuery({ queryKey: ['violation', id], queryFn: () => api<ViolationDetail>(`/violations/${id}`) });

  if (query.isPending) return <Loading />;
  if (query.error) return <div className="page"><Link to="/violations">‹ İhlaller</Link><ErrorBox error={query.error} /></div>;
  const v = query.data;
  const file = (kind: string) => v.files.find((f) => f.kind === kind) ?? null;
  const consensus = (v.details as { decision?: { window: number; positive_frames: number; mean_conf: number } }).decision;

  return (
    <div className="page">
      <Link to="/violations">‹ İhlaller</Link>
      <div className="detail-head">
        <h2><Plate v={v} /></h2>
        <ManualReviewBadge reviewStatus={v.reviewStatus} />
        <ReviewStatus status={v.reviewStatus} />
      </div>
      <p className="muted">
        {v.camera.id} · {v.camera.name}{v.camera.location ? ` · ${v.camera.location}` : ''} · {formatDateTime(v.occurredAt)} · iz #{v.trackId}
      </p>

      {can.review(user.role) && needsManualReview(v) && <ReviewForm v={v} plateUrl={file('PLATE')?.url ?? null} />}

      <div className="evidence-grid">
        <figure className="card"><EvidenceImage url={file('ANNOTATED')?.url ?? null} alt="Analiz görüntüsü" /><figcaption>Analiz görüntüsü</figcaption></figure>
        <figure className="card"><EvidenceImage url={file('ORIGINAL')?.url ?? null} alt="Orijinal görüntü" /><figcaption>Orijinal görüntü</figcaption></figure>
        <figure className="card"><EvidenceVideo url={file('CLIP')?.url ?? null} /><figcaption>İhlal videosu</figcaption></figure>
        <figure className="card">
          {file('PLATE') ? <EvidenceImage url={file('PLATE')!.url} alt="Plaka kırpması" /> : <div className="evidence-missing">Plaka kırpması yok</div>}
          <figcaption>Plaka kırpması</figcaption>
        </figure>
      </div>

      <div className="two-col">
        <section className="card">
          <h3>Kişiler ({v.riderCount} kişi, {v.violatorCount} kasksız)</h3>
          <table className="table compact">
            <thead><tr><th>Konum</th><th>Durum</th><th>Güven</th></tr></thead>
            <tbody>
              {v.riders.map((r, i) => (
                <tr key={i}>
                  <td>{r.position === 'driver' ? 'Sürücü' : r.position === 'passenger' ? 'Yolcu' : '—'}</td>
                  <td>{r.label === 'no_helmet' ? <span className="badge badge-bad">Kasksız</span> : <span className="badge badge-ok">Kasklı</span>}</td>
                  <td>{r.conf.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {consensus && (
            <p className="muted small">Karar penceresi: {consensus.positive_frames}/{consensus.window} kare, ortalama güven {consensus.mean_conf.toFixed(2)}</p>
          )}
        </section>
        <section className="card">
          <h3>OCR okumaları ve uzlaşma</h3>
          <p>
            Sonuç: <strong>{PLATE_STATUS_LABEL[v.plateStatus]}</strong>
            {v.plateText && v.plateStatus === 'READ' && <> · OCR önerisi <span className="plate plate-unconfirmed">{formatPlate(v.plateText)}</span></>}
            {v.plateConf !== null && <> · güven {v.plateConf.toFixed(2)}</>}
          </p>
          <table className="table compact">
            <thead><tr><th>Kare</th><th>Okunan</th><th>Düzeltilmiş</th><th>Güven</th></tr></thead>
            <tbody>
              {v.ocrReads.map((r, i) => (
                <tr key={i}>
                  <td>{r.frameIndex ?? '—'}</td>
                  <td className="mono">{r.rawText || <span className="muted">(boş)</span>}</td>
                  <td className="mono">{r.correctedText ? formatPlate(r.correctedText) : <span className="muted">—</span>}</td>
                  <td>{r.conf.toFixed(2)}</td>
                </tr>
              ))}
              {v.ocrReads.length === 0 && <tr><td colSpan={4} className="muted">Okuma yok</td></tr>}
            </tbody>
          </table>
        </section>
      </div>

      <FilesSection files={v.files} canVerify={can.verifyHash(user.role)} />
      {v.reviewedAt && (
        <section className="card">
          <h3>Görevli incelemesi</h3>
          <p>
            Sonuç: <strong>{REVIEW_STATUS_LABEL[v.reviewStatus] ?? v.reviewStatus}</strong>
            {v.confirmedPlate && <> · onaylı plaka <span className="plate">{formatPlate(v.confirmedPlate)}</span></>}
            {v.plateSource && <> · {PLATE_SOURCE_LABEL[v.plateSource]}</>}
          </p>
          <p className="muted">
            {v.reviewedBy?.fullName ?? '—'} · {formatDateTime(v.reviewedAt)}{v.reviewNote ? ` · "${v.reviewNote}"` : ''}
          </p>
          {can.review(user.role) && <ReviewForm v={v} plateUrl={file('PLATE')?.url ?? null} again />}
        </section>
      )}
      {can.remove(user.role) && <DeleteForm id={v.id} />}
    </div>
  );
}

function FilesSection({ files, canVerify }: { files: EvidenceFile[]; canVerify: boolean }) {
  const [results, setResults] = useState<Record<string, VerifyResult | string>>({});
  const verify = async (f: EvidenceFile) => {
    try {
      const r = await api<VerifyResult>(`/evidence/${f.id}/verify`);
      setResults((s) => ({ ...s, [f.id]: r }));
    } catch (e) {
      setResults((s) => ({ ...s, [f.id]: (e as Error).message }));
    }
  };
  return (
    <section className="card">
      <h3>Kanıt dosyaları ve bütünlük (SHA-256)</h3>
      <table className="table compact">
        <thead><tr><th>Tür</th><th>Boyut</th><th>SHA-256</th><th></th></tr></thead>
        <tbody>
          {files.map((f) => {
            const r = results[f.id];
            return (
              <tr key={f.id}>
                <td>{KIND_LABEL[f.kind] ?? f.kind}</td>
                <td>{f.purgedAt ? <span className="muted">silindi (saklama süresi)</span> : formatBytes(f.sizeBytes)}</td>
                <td className="mono small hash">{f.sha256}</td>
                <td>
                  {canVerify && <button onClick={() => void verify(f)}>Doğrula</button>}{' '}
                  {typeof r === 'string' && <span className="badge badge-bad">{r}</span>}
                  {r && typeof r !== 'string' && (r.purged ? <span className="muted">Dosya silinmiş</span> : r.match ? <span className="badge badge-ok">Eşleşiyor</span> : <span className="badge badge-bad">EŞLEŞMİYOR</span>)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

const PLATE_ERROR = { TR: 'Geçerli bir Türk plakası değil', IN: 'Geçerli bir Hindistan plakası değil (örnek: TS 17 C 3932)' };
const PLATE_EXAMPLE = { TR: '34 ABC 12', IN: 'TS 17 C 3932' };

/**
 * Officer review (decision 74). The plate field is pre-filled only with a READ suggestion; for
 * UNREADABLE / NO_PLATE the officer types the plate from the evidence, or records that it cannot
 * be identified (decision 79).
 */
function ReviewForm({ v, plateUrl, again = false }: { v: ViolationDetail; plateUrl: string | null; again?: boolean }) {
  const qc = useQueryClient();
  const { push } = useToasts();
  const suggestion = v.plateStatus === 'READ' && v.plateText ? v.plateText : null;
  const [open, setOpen] = useState(!again);
  const [plate, setPlate] = useState(formatPlate(v.confirmedPlate ?? suggestion ?? ''));
  const [note, setNote] = useState('');
  const normalized = normalizePlate(plate);
  const plateError = normalized && !isValidPlate(normalized, v.camera.plateFormat) ? PLATE_ERROR[v.camera.plateFormat] : null;
  const m = useMutation({
    mutationFn: (decision: ReviewDecision) =>
      api(`/violations/${v.id}/review`, {
        method: 'PATCH',
        body: { decision, plateText: decision === 'CONFIRMED' ? normalized : undefined, note: note.trim() || undefined },
      }),
    onSuccess: () => {
      push({ text: 'İnceleme kaydedildi' });
      void qc.invalidateQueries({ queryKey: ['violation', v.id] });
      void qc.invalidateQueries({ queryKey: ['violations'] });
      void qc.invalidateQueries({ queryKey: ['search'] });
      void qc.invalidateQueries({ queryKey: ['stats'] });
    },
  });
  if (!open) return <button onClick={() => setOpen(true)}>İncelemeyi değiştir</button>;
  const changed = suggestion !== null && normalized !== suggestion;
  return (
    <section className="card review-card">
      <h3>{again ? 'İncelemeyi değiştir' : 'Görevli incelemesi'}</h3>
      <p className="muted small">
        Hiçbir ihlal görevli onayı olmadan kesinleşmez. Plakayı aşağıdaki kırpmadan kontrol edin
        {suggestion ? '; alandaki değer OCR önerisidir.' : '; OCR plakayı okuyamadı, plakayı siz girin.'}
      </p>
      {plateUrl ? <EvidenceImage url={plateUrl} alt="Plaka kırpması (büyük)" className="plate-crop-large" /> : <div className="evidence-missing">Plaka kırpması yok</div>}
      <div className="form-row">
        <Field label={suggestion ? 'Plaka (OCR önerisi, gerekirse düzeltin)' : 'Plaka'}>
          <input value={plate} onChange={(e) => setPlate(e.target.value)} placeholder={PLATE_EXAMPLE[v.camera.plateFormat]} />
        </Field>
        <Field label="Not"><input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
      </div>
      {plateError && <div className="error-box">{plateError}</div>}
      {changed && !plateError && normalized && <p className="small muted">OCR önerisi düzeltilecek: {formatPlate(suggestion)} → {formatPlate(normalized)}</p>}
      <ErrorBox error={m.error} />
      <div className="actions">
        <button className="primary" disabled={m.isPending || !normalized || Boolean(plateError)} onClick={() => m.mutate('CONFIRMED')}>
          {changed ? 'Düzeltilmiş plakayla onayla' : 'İhlali onayla'}
        </button>
        <button disabled={m.isPending} onClick={() => m.mutate('PLATE_UNIDENTIFIED')}>Plaka tespit edilemedi</button>
        <button className="danger" disabled={m.isPending} onClick={() => m.mutate('REJECTED')}>Reddet (ihlal değil)</button>
      </div>
    </section>
  );
}

function DeleteForm({ id }: { id: string }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { push } = useToasts();
  const [reason, setReason] = useState('');
  const m = useMutation({
    mutationFn: () => api(`/violations/${id}`, { method: 'DELETE', body: { reason: reason.trim() } }),
    onSuccess: () => {
      push({ text: 'İhlal silindi (soft delete)' });
      void qc.invalidateQueries({ queryKey: ['violations'] });
      navigate('/violations');
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (confirm('Bu ihlal listeden kaldırılacak. Emin misiniz?')) m.mutate();
  };
  return (
    <form className="card" onSubmit={submit}>
      <h3>Sil</h3>
      <Field label="Gerekçe (zorunlu, en az 5 karakter)">
        <input value={reason} onChange={(e) => setReason(e.target.value)} minLength={5} maxLength={1000} required />
      </Field>
      <ErrorBox error={m.error} />
      <button className="danger" disabled={m.isPending || reason.trim().length < 5}>Sil</button>
    </form>
  );
}
