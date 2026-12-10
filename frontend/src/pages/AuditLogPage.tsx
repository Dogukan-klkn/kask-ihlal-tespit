// Audit Log (Admin, Auditor; FR-24). Read-only by design: the database user cannot change it.
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router';
import { api } from '../api/client';
import type { AuditEntry, Page } from '../api/types';
import { ErrorBox, Field, Loading, Pagination } from '../components/ui';
import { dayEnd, dayStart } from '../hooks/queries';
import { formatDateTime } from '../lib/format';

const ACTIONS = [
  'LOGIN_SUCCESS', 'LOGIN_FAILED', 'LOGIN_RATE_LIMITED', 'USER_CREATED', 'USER_UPDATED', 'CAMERA_CREATED', 'CAMERA_UPDATED',
  'CAMERA_KEY_ROTATED', 'VIOLATION_INGESTED', 'VIOLATION_INGEST_REJECTED', 'VIOLATION_VIEWED', 'VIOLATION_REVIEWED',
  'VIOLATION_DELETED', 'EVIDENCE_ACCESSED', 'EVIDENCE_VERIFIED', 'RETENTION_PURGE',
];

export function AuditLogPage() {
  const [params, setParams] = useSearchParams();
  const f = {
    action: params.get('action') ?? '',
    entityId: params.get('entityId') ?? '',
    from: params.get('from') ?? '',
    to: params.get('to') ?? '',
    page: Number(params.get('page') ?? 1),
  };
  const logs = useQuery({
    queryKey: ['audit', f],
    queryFn: () => api<Page<AuditEntry>>('/audit-logs', { query: { action: f.action, entityId: f.entityId.trim(), from: dayStart(f.from), to: dayEnd(f.to), page: f.page, pageSize: 50 } }),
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
      <h2>Audit Log</h2>
      <div className="filters">
        <Field label="İşlem">
          <select value={f.action} onChange={(e) => set('action', e.target.value)}>
            <option value="">Tümü</option>
            {ACTIONS.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </Field>
        <Field label="Varlık kimliği"><input value={f.entityId} onChange={(e) => set('entityId', e.target.value)} placeholder="ihlal / dosya / kamera" /></Field>
        <Field label="Başlangıç"><input type="date" value={f.from} onChange={(e) => set('from', e.target.value)} /></Field>
        <Field label="Bitiş"><input type="date" value={f.to} onChange={(e) => set('to', e.target.value)} /></Field>
        <button onClick={() => setParams(new URLSearchParams())}>Temizle</button>
      </div>
      <ErrorBox error={logs.error} />
      {logs.isPending ? <Loading /> : logs.data && (
        <>
          <table className="table compact">
            <thead><tr><th>#</th><th>Zaman</th><th>İşlem</th><th>Aktör</th><th>Varlık</th><th>IP</th><th>Ayrıntı</th></tr></thead>
            <tbody>
              {logs.data.items.map((a) => (
                <tr key={a.id}>
                  <td>{a.id}</td>
                  <td className="nowrap">{formatDateTime(a.at)}</td>
                  <td className="mono small">{a.action}</td>
                  <td className="small">{a.actorType}{a.userId ? <div className="muted mono">{a.userId}</div> : null}</td>
                  <td className="small">{a.entityType ?? '—'}{a.entityId ? <div className="muted mono">{a.entityId}</div> : null}</td>
                  <td className="small">{a.ip ?? '—'}</td>
                  <td className="mono small details">{a.details ? JSON.stringify(a.details) : ''}</td>
                </tr>
              ))}
              {logs.data.items.length === 0 && <tr><td colSpan={7} className="muted">Kayıt yok.</td></tr>}
            </tbody>
          </table>
          <Pagination page={logs.data.page} pageSize={logs.data.pageSize} total={logs.data.total} onPage={(p) => set('page', String(p))} />
        </>
      )}
    </div>
  );
}
