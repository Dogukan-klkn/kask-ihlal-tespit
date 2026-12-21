// Kameralar (Admin, FR-34): the API key is shown once, on creation or rotation.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { api } from '../api/client';
import type { Camera } from '../api/types';
import { CameraStatus, ErrorBox, Field, Loading } from '../components/ui';
import { formatDateTime } from '../lib/format';
import type { PlateFormat } from '../lib/plate';

const COUNTRY: Record<PlateFormat, string> = { TR: 'Türkiye', IN: 'Hindistan' };

type CameraResult = { camera: Camera; apiKey?: string };

export function CamerasPage() {
  const qc = useQueryClient();
  const cameras = useQuery({ queryKey: ['cameras', 'all'], queryFn: () => api<Camera[]>('/cameras') });
  const [newKey, setNewKey] = useState<{ cameraId: string; apiKey: string } | null>(null);
  const [editing, setEditing] = useState<Camera | null>(null);
  const refresh = () => void qc.invalidateQueries({ queryKey: ['cameras'] });

  const rotate = useMutation({
    mutationFn: (id: string) => api<CameraResult>(`/cameras/${id}`, { method: 'PATCH', body: { rotateKey: true } }),
    onSuccess: (r) => { setNewKey({ cameraId: r.camera.id, apiKey: r.apiKey! }); refresh(); },
  });

  return (
    <div className="page">
      <h2>Kameralar</h2>
      {newKey && (
        <div className="card key-box">
          <strong>{newKey.cameraId} için API anahtarı</strong>
          <p className="small">Bu anahtar yalnızca şimdi gösterilir; sunucuda yalnızca özeti (hash) saklanır. Edge yapılandırmasına kopyalayın.</p>
          <code className="mono">{newKey.apiKey}</code>
          <div className="actions">
            <button onClick={() => void navigator.clipboard?.writeText(newKey.apiKey)}>Kopyala</button>
            <button onClick={() => setNewKey(null)}>Kapat</button>
          </div>
        </div>
      )}
      <ErrorBox error={cameras.error ?? rotate.error} />
      {cameras.isPending ? <Loading /> : cameras.data && (
        <table className="table">
          <thead><tr><th>Kimlik</th><th>Ad</th><th>Konum</th><th>Görüntü adresi</th><th>Plaka</th><th>Durum</th><th>Son sinyal</th><th></th></tr></thead>
          <tbody>
            {cameras.data.map((c) => (
              <tr key={c.id}>
                <td>{c.id}</td><td>{c.name}</td><td>{c.location ?? '—'}</td>
                <td className="small mono">{c.streamUrl ?? '—'}</td>
                <td>{COUNTRY[c.plateFormat]}</td>
                <td><CameraStatus status={c.status} /></td>
                <td>{formatDateTime(c.lastSeenAt)}</td>
                <td className="nowrap">
                  <button onClick={() => setEditing(c)}>Düzenle</button>{' '}
                  <button disabled={rotate.isPending} onClick={() => confirm(`${c.id} için yeni anahtar üretilsin mi? Eski anahtar hemen geçersiz olur.`) && rotate.mutate(c.id)}>Anahtar yenile</button>
                </td>
              </tr>
            ))}
            {cameras.data.length === 0 && <tr><td colSpan={8} className="muted">Kamera yok.</td></tr>}
          </tbody>
        </table>
      )}
      {editing ? (
        <CameraForm key={editing.id} camera={editing} onDone={() => { setEditing(null); refresh(); }} />
      ) : (
        <CameraForm onDone={(r) => { if (r?.apiKey) setNewKey({ cameraId: r.camera.id, apiKey: r.apiKey }); refresh(); }} />
      )}
    </div>
  );
}

function CameraForm({ camera, onDone }: { camera?: Camera; onDone: (r?: CameraResult) => void }) {
  const [id, setId] = useState(camera?.id ?? '');
  const [name, setName] = useState(camera?.name ?? '');
  const [location, setLocation] = useState(camera?.location ?? '');
  const [streamUrl, setStreamUrl] = useState(camera?.streamUrl ?? '');
  const [plateFormat, setPlateFormat] = useState<PlateFormat>(camera?.plateFormat ?? 'TR');
  const m = useMutation({
    mutationFn: () => {
      const body = { name: name.trim(), location: location.trim() || undefined, streamUrl: streamUrl.trim() || undefined, plateFormat };
      return camera
        ? api<CameraResult>(`/cameras/${camera.id}`, { method: 'PATCH', body })
        : api<CameraResult>('/cameras', { method: 'POST', body: { id: id.trim().toUpperCase(), ...body } });
    },
    onSuccess: (r) => {
      if (!camera) { setId(''); setName(''); setLocation(''); setStreamUrl(''); setPlateFormat('TR'); }
      onDone(r);
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); m.mutate(); };
  return (
    <form className="card" onSubmit={submit}>
      <h3>{camera ? `${camera.id} düzenle` : 'Yeni kamera'}</h3>
      <div className="form-row">
        {!camera && <Field label="Kimlik"><input value={id} onChange={(e) => setId(e.target.value)} placeholder="CAM-03" required pattern="[A-Za-z][A-Za-z0-9]*(-[A-Za-z0-9]+)*" /></Field>}
        <Field label="Ad"><input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} /></Field>
        <Field label="Konum"><input value={location} onChange={(e) => setLocation(e.target.value)} maxLength={200} /></Field>
        <Field label="Görüntü adresi (MJPEG)"><input value={streamUrl} onChange={(e) => setStreamUrl(e.target.value)} placeholder="http://localhost:8001/stream/CAM-01.mjpg" /></Field>
        <Field label="Plaka ülkesi (edge ayarıyla aynı olmalı)">
          <select value={plateFormat} onChange={(e) => setPlateFormat(e.target.value as PlateFormat)}>
            {Object.entries(COUNTRY).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
          </select>
        </Field>
      </div>
      <ErrorBox error={m.error} />
      <div className="actions">
        <button className="primary" disabled={m.isPending}>{camera ? 'Kaydet' : 'Ekle'}</button>
        {camera && <button type="button" onClick={() => onDone()}>Vazgeç</button>}
      </div>
    </form>
  );
}
