// Plaka Arama (FR-32): only violations are stored, so only past violations can be found (12).
import { useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api/client';
import type { Page, ViolationListItem } from '../api/types';
import { Thumbnail } from '../components/Evidence';
import { ErrorBox, Loading, ManualReviewBadge, Pagination, Plate, ReviewStatus } from '../components/ui';
import { formatDateTime } from '../lib/format';
import { formatPlate, normalizePlate } from '../lib/plate';

export function PlateSearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const page = Number(params.get('page') ?? 1);
  const [input, setInput] = useState(q ? formatPlate(q) : '');
  const query = useQuery({
    queryKey: ['search', q, page],
    queryFn: () => api<Page<ViolationListItem> & { query: string }>('/search/plates', { query: { q, page, pageSize: 20 } }),
    enabled: q.length >= 2,
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setParams({ q: normalizePlate(input) });
  };
  const tooShort = normalizePlate(input).length < 2;

  return (
    <div className="page">
      <h2>Plaka Arama</h2>
      <form className="filters" onSubmit={submit}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="34 ABC 12 veya plakanın başı (34 ABC)" autoFocus />
        <button className="primary" disabled={tooShort}>Ara</button>
      </form>
      <p className="muted small">Boşluk ve büyük/küçük harf fark etmez. Sistem yalnızca ihlal kayıtlarını saklar; arama geçmiş ihlalleri listeler.</p>
      <ErrorBox error={query.error} />
      {q && query.isPending && <Loading />}
      {query.data && (
        <>
          <table className="table">
            <thead><tr><th></th><th>Plaka</th><th>Zaman</th><th>Kamera</th><th>Kişi / kasksız</th><th>İnceleme</th></tr></thead>
            <tbody>
              {query.data.items.map((v) => (
                <tr key={v.id}>
                  <td><Link to={`/violations/${v.id}`}><Thumbnail url={v.thumbnailUrl} /></Link></td>
                  <td><Link to={`/violations/${v.id}`}><Plate text={v.plateText} status={v.plateStatus} /></Link> <ManualReviewBadge plateStatus={v.plateStatus} /></td>
                  <td>{formatDateTime(v.occurredAt)}</td>
                  <td>{v.cameraId}</td>
                  <td>{v.riderCount} / {v.violatorCount}</td>
                  <td><ReviewStatus status={v.reviewStatus} /></td>
                </tr>
              ))}
              {query.data.items.length === 0 && <tr><td colSpan={6} className="muted">"{formatPlate(q)}" ile başlayan ihlal kaydı yok.</td></tr>}
            </tbody>
          </table>
          <Pagination page={query.data.page} pageSize={query.data.pageSize} total={query.data.total} onPage={(p) => setParams({ q, page: String(p) })} />
        </>
      )}
    </div>
  );
}
