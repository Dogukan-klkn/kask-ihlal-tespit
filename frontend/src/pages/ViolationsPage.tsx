// İhlaller (11.1, FR-30): filters live in the URL so a filtered list can be shared or reloaded.
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router';
import { api } from '../api/client';
import type { Page, ViolationListItem } from '../api/types';
import { Thumbnail } from '../components/Evidence';
import { ErrorBox, Field, Loading, ManualReviewBadge, Pagination, Plate, ReviewStatus } from '../components/ui';
import { dayEnd, dayStart, useLiveCameras } from '../hooks/queries';
import { formatDateTime } from '../lib/format';

const PAGE_SIZE = 20;

export function ViolationsPage() {
  const [params, setParams] = useSearchParams();
  const f = {
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
    cameraId: params.get('cameraId') ?? '',
    plateStatus: params.get('plateStatus') ?? '',
    reviewStatus: params.get('reviewStatus') ?? '',
    order: params.get('order') ?? '',
    page: Number(params.get('page') ?? 1),
  };
  const cameras = useLiveCameras();
  const query = useQuery({
    queryKey: ['violations', f],
    queryFn: () =>
      api<Page<ViolationListItem>>('/violations', {
        query: { from: dayStart(f.from), to: dayEnd(f.to), cameraId: f.cameraId, plateStatus: f.plateStatus, reviewStatus: f.reviewStatus, order: f.order, page: f.page, pageSize: PAGE_SIZE },
      }),
    placeholderData: keepPreviousData,
  });

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== 'page') next.delete('page');
    setParams(next);
  };

  return (
    <div className="page">
      <h2>İhlaller</h2>
      <div className="filters">
        <Field label="Başlangıç"><input type="date" value={f.from} onChange={(e) => set('from', e.target.value)} /></Field>
        <Field label="Bitiş"><input type="date" value={f.to} onChange={(e) => set('to', e.target.value)} /></Field>
        <Field label="Kamera">
          <select value={f.cameraId} onChange={(e) => set('cameraId', e.target.value)}>
            <option value="">Tümü</option>
            {cameras.data?.map((c) => <option key={c.id} value={c.id}>{c.id} · {c.name}</option>)}
          </select>
        </Field>
        <Field label="Plaka durumu">
          <select value={f.plateStatus} onChange={(e) => set('plateStatus', e.target.value)}>
            <option value="">Tümü</option>
            <option value="READ">Okundu</option>
            <option value="UNREADABLE">Okunamadı</option>
            <option value="NO_PLATE">Plaka yok</option>
          </select>
        </Field>
        <Field label="İnceleme">
          <select value={f.reviewStatus} onChange={(e) => set('reviewStatus', e.target.value)}>
            <option value="">Tümü</option>
            <option value="PENDING">Bekliyor</option>
            <option value="CONFIRMED">Onaylandı</option>
            <option value="PLATE_UNIDENTIFIED">Plaka tespit edilemedi</option>
            <option value="REJECTED">Reddedildi</option>
          </select>
        </Field>
        <Field label="Sıra">
          <select value={f.order} onChange={(e) => set('order', e.target.value)}>
            <option value="">En yeni önce</option>
            <option value="asc">En eski önce</option>
          </select>
        </Field>
        <button onClick={() => setParams(new URLSearchParams())}>Temizle</button>
        <button className="primary" onClick={() => setParams(new URLSearchParams({ reviewStatus: 'PENDING', order: 'asc' }))}>İnceleme kuyruğu</button>
      </div>
      <ErrorBox error={query.error} />
      {query.isPending ? (
        <Loading />
      ) : query.data ? (
        <>
          <table className="table">
            <thead>
              <tr><th></th><th>Zaman</th><th>Kamera</th><th>Plaka</th><th>Kişi</th><th>Kasksız</th><th>İnceleme</th></tr>
            </thead>
            <tbody>
              {query.data.items.map((v) => (
                <tr key={v.id}>
                  <td><Link to={`/violations/${v.id}`}><Thumbnail url={v.thumbnailUrl} /></Link></td>
                  <td><Link to={`/violations/${v.id}`}>{formatDateTime(v.occurredAt)}</Link></td>
                  <td>{v.cameraId}</td>
                  <td><Plate v={v} /> <ManualReviewBadge reviewStatus={v.reviewStatus} /></td>
                  <td>{v.riderCount}</td>
                  <td>{v.violatorCount}</td>
                  <td><ReviewStatus status={v.reviewStatus} /></td>
                </tr>
              ))}
              {query.data.items.length === 0 && <tr><td colSpan={7} className="muted">Kayıt yok.</td></tr>}
            </tbody>
          </table>
          <Pagination page={query.data.page} pageSize={query.data.pageSize} total={query.data.total} onPage={(p) => set('page', String(p))} />
        </>
      ) : null}
    </div>
  );
}
