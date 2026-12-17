// İstatistikler (FR-33): headline numbers as stat tiles, two single-series bar charts
// (one hue, no legend, hover tooltip) with a table view of the same numbers.
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../api/client';
import type { StatsSummary } from '../api/types';
import { ErrorBox, Field, Loading } from '../components/ui';
import { dayEnd, dayStart, today } from '../hooks/queries';
import { formatPercent } from '../lib/format';

interface ByHour { hours: { hour: number; count: number }[] }
interface ByCamera { cameras: { cameraId: string; name: string; violations: number; motorcycleCount: number; violationRate: number | null }[] }

export function StatsPage() {
  const [from, setFrom] = useState(today());
  const [to, setTo] = useState(today());
  const range = { from: dayStart(from), to: from === to && to === today() ? undefined : dayEnd(to) };
  const summary = useQuery({ queryKey: ['stats', 'summary', range], queryFn: () => api<StatsSummary>('/stats/summary', { query: range }) });
  const byHour = useQuery({ queryKey: ['stats', 'by-hour', range], queryFn: () => api<ByHour>('/stats/by-hour', { query: range }) });
  const byCamera = useQuery({ queryKey: ['stats', 'by-camera', range], queryFn: () => api<ByCamera>('/stats/by-camera', { query: range }) });

  return (
    <div className="page">
      <h2>İstatistikler</h2>
      <div className="filters">
        <Field label="Başlangıç"><input type="date" value={from} max={to} onChange={(e) => e.target.value && setFrom(e.target.value)} /></Field>
        <Field label="Bitiş"><input type="date" value={to} min={from} onChange={(e) => e.target.value && setTo(e.target.value)} /></Field>
        <button onClick={() => { setFrom(today()); setTo(today()); }}>Bugün</button>
      </div>
      <ErrorBox error={summary.error ?? byHour.error ?? byCamera.error} />
      {summary.isPending ? <Loading /> : summary.data && (
        <div className="tiles">
          <Tile label="Motosiklet sayısı" value={summary.data.motorcycleCount.toLocaleString('tr-TR')} />
          <Tile label="İhlal (onaylı)" value={summary.data.totalViolations.toLocaleString('tr-TR')} hint={`${summary.data.plateUnidentified.toLocaleString('tr-TR')} tanesinde plaka tespit edilemedi`} />
          <Tile label="İhlal oranı" value={formatPercent(summary.data.violationRate)} hint="onaylı ihlal / motosiklet" />
          <Tile label="İnceleme bekleyen" value={summary.data.pendingReview.toLocaleString('tr-TR')} hint={`tespit edilen ${summary.data.detectedViolations.toLocaleString('tr-TR')}, reddedilen ${summary.data.rejectedViolations.toLocaleString('tr-TR')}`} />
          <Tile label="OCR okuma oranı" value={formatPercent(summary.data.ocrReadRate)} hint="plakası okunan tespitler" />
          <Tile label="OCR kabul oranı" value={formatPercent(summary.data.ocrAcceptedRate)} hint="önerisi görevlice aynen onaylanan okumalar" />
        </div>
      )}
      {summary.data && <p className="muted small">Saat dilimi: {summary.data.timezone}. İhlal sayıları ve grafikler yalnızca görevlinin onayladığı ihlalleri sayar; bekleyen, reddedilen ve silinen ihlaller sayılmaz.</p>}

      <ChartCard title="Saatlere göre ihlal">
        {byHour.data && (
          <SingleSeriesBars
            data={byHour.data.hours.map((h) => ({ label: String(h.hour).padStart(2, '0'), value: h.count }))}
            valueName="İhlal"
            labelHeader="Saat"
          />
        )}
      </ChartCard>
      <ChartCard title="Kameralara göre ihlal">
        {byCamera.data && (
          byCamera.data.cameras.length === 0 ? <p className="muted">Kamera yok.</p> : (
            <>
              <SingleSeriesBars data={byCamera.data.cameras.map((c) => ({ label: c.cameraId, value: c.violations }))} valueName="İhlal" labelHeader="Kamera" />
              <table className="table compact">
                <thead><tr><th>Kamera</th><th>Ad</th><th>İhlal</th><th>Motosiklet</th><th>İhlal oranı</th></tr></thead>
                <tbody>
                  {byCamera.data.cameras.map((c) => (
                    <tr key={c.cameraId}><td>{c.cameraId}</td><td>{c.name}</td><td>{c.violations}</td><td>{c.motorcycleCount}</td><td>{formatPercent(c.violationRate)}</td></tr>
                  ))}
                </tbody>
              </table>
            </>
          )
        )}
      </ChartCard>
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="tile card">
      <div className="tile-label">{label}</div>
      <div className="tile-value">{value}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  );
}

function ChartCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card chart-card">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

/** One series: one hue, no legend, thin rounded bars, recessive grid, tooltip, table toggle. */
function SingleSeriesBars({ data, valueName, labelHeader }: { data: { label: string; value: number }[]; valueName: string; labelHeader: string }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <div className="viz-root">
      <div className="chart-tools">
        <button className="link-btn" onClick={() => setAsTable((t) => !t)}>{asTable ? 'Grafik' : 'Tablo'}</button>
      </div>
      {asTable ? (
        <table className="table compact">
          <thead><tr><th>{labelHeader}</th><th>{valueName}</th></tr></thead>
          <tbody>{data.map((d) => <tr key={d.label}><td>{d.label}</td><td>{d.value}</td></tr>)}</tbody>
        </table>
      ) : (
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: 'var(--axis)' }} tick={{ fill: 'var(--text-secondary)', fontSize: 12 }} />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fill: 'var(--text-secondary)', fontSize: 12 }} />
            <Tooltip
              cursor={{ fill: 'var(--hover)' }}
              formatter={(v) => [String(v), valueName]}
              labelFormatter={(l) => `${labelHeader}: ${String(l)}`}
              contentStyle={{ borderRadius: 6, border: '1px solid var(--border)', color: 'var(--text-primary)' }}
            />
            <Bar dataKey="value" name={valueName} fill="var(--series-1)" maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
