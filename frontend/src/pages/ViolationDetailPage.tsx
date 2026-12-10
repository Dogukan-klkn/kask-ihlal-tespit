// İhlal Detayı (11.1, FR-26, FR-27, FR-31).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { api } from '../api/client';
import type { EvidenceFile, VerifyResult, ViolationDetail } from '../api/types';
import { useUser } from '../auth/AuthContext';
import { EvidenceImage, EvidenceVideo } from '../components/Evidence';
import { useToasts } from '../components/Toasts';
import { ErrorBox, Field, Loading, ManualReviewBadge, Plate, ReviewStatus } from '../components/ui';
import { can } from '../lib/access';
import { formatBytes, formatDateTime, PLATE_STATUS_LABEL } from '../lib/format';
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
        <h2><Plate text={v.plateText} status={v.plateStatus} /></h2>
        <ManualReviewBadge plateStatus={v.plateStatus} />
        <ReviewStatus status={v.reviewStatus} />
      </div>
      <p className="muted">
        {v.camera.id} · {v.camera.name}{v.camera.location ? ` · ${v.camera.location}` : ''} · {formatDateTime(v.occurredAt)} · iz #{v.trackId}
      </p>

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
            {v.plateText && <> · <span className="plate">{formatPlate(v.plateText)}</span></>}
            {v.plateConf !== null && <> · güven {v.plateConf.toFixed(2)}</>}
          </p>
          <table className="table compact">
            <thead><tr><th>Kare</th><th>Okunan</th><th>Güven</th></tr></thead>
            <tbody>
              {v.ocrReads.map((r, i) => (
                <tr key={i}><td>{r.frameIndex ?? '—'}</td><td className="mono">{r.rawText || <span className="muted">(boş)</span>}</td><td>{r.conf.toFixed(2)}</td></tr>
              ))}
              {v.ocrReads.length === 0 && <tr><td colSpan={3} className="muted">Okuma yok</td></tr>}
            </tbody>
          </table>
        </section>
      </div>

      <FilesSection files={v.files} canVerify={can.verifyHash(user.role)} />
      {v.reviewedAt && (
        <p className="muted">
          İnceleme: {v.reviewedBy?.fullName ?? '—'} · {formatDateTime(v.reviewedAt)}{v.reviewNote ? ` · "${v.reviewNote}"` : ''}
        </p>
      )}
      {can.review(user.role) && <ReviewForm v={v} />}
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

function ReviewForm({ v }: { v: ViolationDetail }) {
  const qc = useQueryClient();
  const { push } = useToasts();
  const [plate, setPlate] = useState(v.plateText ? formatPlate(v.plateText) : '');
  const [note, setNote] = useState('');
  const normalized = normalizePlate(plate);
  const plateError = normalized && !isValidPlate(normalized) ? 'Geçerli bir Türk plakası değil' : null;
  const m = useMutation({
    mutationFn: (decision: 'CONFIRMED' | 'REJECTED') =>
      api(`/violations/${v.id}/review`, { method: 'PATCH', body: { decision, plateText: normalized || undefined, note: note.trim() || undefined } }),
    onSuccess: () => {
      push({ text: 'İnceleme kaydedildi' });
      void qc.invalidateQueries({ queryKey: ['violation', v.id] });
      void qc.invalidateQueries({ queryKey: ['violations'] });
    },
  });
  return (
    <section className="card">
      <h3>Manuel inceleme</h3>
      <div className="form-row">
        <Field label="Plaka (düzeltme)">
          <input value={plate} onChange={(e) => setPlate(e.target.value)} placeholder="34 ABC 12" />
        </Field>
        <Field label="Not"><input value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
      </div>
      {plateError && <div className="error-box">{plateError}</div>}
      <ErrorBox error={m.error} />
      <div className="actions">
        <button className="primary" disabled={m.isPending || Boolean(plateError)} onClick={() => m.mutate('CONFIRMED')}>Onayla</button>
        <button className="danger" disabled={m.isPending || Boolean(plateError)} onClick={() => m.mutate('REJECTED')}>Reddet</button>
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
