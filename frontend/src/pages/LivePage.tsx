// Canlı Monitör (11.1, FR-28, FR-34): MJPEG from the edge, camera status, latest violations.
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { DemoPanel } from '../components/DemoPanel';
import { CameraStatus, ErrorBox, Loading, ManualReviewBadge, Plate } from '../components/ui';
import { useLiveCameras } from '../hooks/queries';
import { formatDateTime } from '../lib/format';
import { useRealtime } from '../socket/RealtimeProvider';

export function LivePage() {
  const cameras = useLiveCameras();
  const { recent } = useRealtime();
  const [selected, setSelected] = useState<string | null>(null);
  const [streamError, setStreamError] = useState(false);

  useEffect(() => {
    if (!selected && cameras.data?.length) setSelected(cameras.data[0].id);
  }, [cameras.data, selected]);
  useEffect(() => setStreamError(false), [selected]);

  if (cameras.isPending) return <Loading />;
  if (cameras.error) return <ErrorBox error={cameras.error} />;
  const cam = cameras.data.find((c) => c.id === selected) ?? null;
  const strip = recent.filter((v) => !selected || v.cameraId === selected);

  return (
    <div className="page">
      <h2>Canlı Monitör</h2>
      <DemoPanel />
      {cameras.data.length === 0 ? (
        <p className="muted">Kayıtlı kamera yok. Admin "Kameralar" sayfasından ekleyebilir.</p>
      ) : (
        <div className="live-grid">
          <div className="camera-list">
            {cameras.data.map((c) => (
              <button key={c.id} className={`camera-item ${c.id === selected ? 'active' : ''}`} onClick={() => setSelected(c.id)}>
                <strong>{c.id}</strong> <CameraStatus status={c.status} />
                <div className="muted small">{c.name}{c.location ? ` · ${c.location}` : ''}</div>
                <div className="muted small">Son sinyal: {formatDateTime(c.lastSeenAt)}</div>
              </button>
            ))}
          </div>
          <div className="stream card">
            {cam?.streamUrl && !streamError ? (
              // MJPEG over HTTP straight from the edge (5.4); only annotated frames, no evidence.
              <img key={cam.id} src={cam.streamUrl} alt={`${cam.id} canlı görüntü`} onError={() => setStreamError(true)} />
            ) : (
              <div className="stream-empty">
                {cam?.streamUrl ? 'Görüntü alınamıyor (edge servisi çalışmıyor olabilir).' : 'Bu kamera için görüntü adresi tanımlı değil.'}
              </div>
            )}
          </div>
        </div>
      )}
      <h3>Son ihlaller {selected ? `· ${selected}` : ''}</h3>
      {strip.length === 0 ? (
        <p className="muted">Bu oturumda henüz yeni ihlal gelmedi.</p>
      ) : (
        <div className="strip">
          {strip.map((v) => (
            <Link key={v.id} to={`/violations/${v.id}`} className="strip-item card">
              <div><Plate v={v} /></div>
              <div className="small">{v.cameraId} · {v.riderCount} kişi, {v.violatorCount} kasksız</div>
              <div className="muted small">{formatDateTime(v.occurredAt)}</div>
              <ManualReviewBadge reviewStatus={v.reviewStatus} />
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
