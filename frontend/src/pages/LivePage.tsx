// Canlı Monitör (11.1, FR-28, FR-34): MJPEG from the edge, camera status, latest violations.
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { DemoPanel } from '../components/DemoPanel';
import { CameraStatus, ErrorBox, Loading, ManualReviewBadge, Plate, ReviewStatus } from '../components/ui';
import { useUser } from '../auth/AuthContext';
import { useLiveCameras } from '../hooks/queries';
import { loadFilters, saveFilters } from '../lib/filterMemory';
import { formatDateTime, needsManualReview } from '../lib/format';
import { countByCategory, DEFAULT_CATEGORY, isStripCategory, STRIP_CATEGORIES, stripCategory, type StripCategory } from '../lib/liveStrip';
import { useRealtime } from '../socket/RealtimeProvider';

export function LivePage() {
  const cameras = useLiveCameras();
  const { recent } = useRealtime();
  const user = useUser();
  // Review category of the strip (decision 101); kept for the tab like the list filters.
  const [category, setCategoryState] = useState<StripCategory>(() => {
    const saved = loadFilters('live', user.id);
    return isStripCategory(saved) ? saved : DEFAULT_CATEGORY;
  });
  const setCategory = (c: StripCategory) => {
    setCategoryState(c);
    saveFilters('live', user.id, c === DEFAULT_CATEGORY ? '' : c);
  };
  const [selected, setSelected] = useState<string | null>(null);
  const [streamError, setStreamError] = useState(false);

  useEffect(() => {
    if (!selected && cameras.data?.length) setSelected(cameras.data[0].id);
  }, [cameras.data, selected]);
  useEffect(() => setStreamError(false), [selected]);

  if (cameras.isPending) return <Loading />;
  if (cameras.error) return <ErrorBox error={cameras.error} />;
  const cam = cameras.data.find((c) => c.id === selected) ?? null;
  const forCamera = recent.filter((v) => !selected || v.cameraId === selected);
  const counts = countByCategory(forCamera);
  const strip = forCamera.filter((v) => stripCategory(v.reviewStatus) === category);
  const label = STRIP_CATEGORIES.find((c) => c.id === category)!.label;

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
      <div className="strip-tabs" role="tablist" aria-label="İnceleme durumu">
        {STRIP_CATEGORIES.map((c) => (
          <button key={c.id} role="tab" aria-selected={c.id === category} className={`strip-tab ${c.id === category ? 'active' : ''}`} onClick={() => setCategory(c.id)}>
            {c.label} <span className="strip-count">{counts[c.id]}</span>
          </button>
        ))}
      </div>
      {forCamera.length === 0 ? (
        <p className="muted">Bu oturumda henüz yeni ihlal gelmedi.</p>
      ) : strip.length === 0 ? (
        <p className="muted">"{label}" durumunda ihlal yok.</p>
      ) : (
        <div className="strip">
          {strip.map((v) => (
            <Link key={v.id} to={`/violations/${v.id}`} className="strip-item card">
              <div><Plate v={v} /></div>
              <div className="small">{v.cameraId} · {v.riderCount} kişi, {v.violatorCount} kasksız</div>
              <div className="muted small">{formatDateTime(v.occurredAt)}</div>
              {needsManualReview(v) ? <ManualReviewBadge reviewStatus={v.reviewStatus} /> : <div><ReviewStatus status={v.reviewStatus} /></div>}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
