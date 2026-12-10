// Evidence is only reachable through GET /evidence/:fileId with a bearer token (decision 50),
// so <img src> cannot point at it directly: fetch as a blob and show an object URL.
import { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';

function useEvidenceBlob(url: string | null): { src: string | null; error: string | null } {
  const [state, setState] = useState<{ src: string | null; error: string | null }>({ src: null, error: null });
  useEffect(() => {
    if (!url) return;
    let objectUrl: string | null = null;
    let cancelled = false;
    setState({ src: null, error: null });
    apiFetch(url)
      .then((r) => r.blob())
      .then((b) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(b);
        setState({ src: objectUrl, error: null });
      })
      .catch((e: Error) => !cancelled && setState({ src: null, error: e.message }));
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);
  return state;
}

export function EvidenceImage({ url, alt, className }: { url: string | null; alt: string; className?: string }) {
  const { src, error } = useEvidenceBlob(url);
  if (!url) return <div className={`evidence-missing ${className ?? ''}`}>Dosya yok (silinmiş olabilir)</div>;
  if (error) return <div className={`evidence-missing ${className ?? ''}`}>{error}</div>;
  if (!src) return <div className={`evidence-loading ${className ?? ''}`}>Yükleniyor…</div>;
  return <img src={src} alt={alt} className={className} />;
}

export function EvidenceVideo({ url }: { url: string | null }) {
  const { src, error } = useEvidenceBlob(url);
  if (!url) return <div className="evidence-missing">Video yok (silinmiş olabilir)</div>;
  if (error) return <div className="evidence-missing">{error}</div>;
  if (!src) return <div className="evidence-loading">Video yükleniyor…</div>;
  return <video src={src} controls className="evidence-video" />;
}

/** Small list thumbnail; loaded lazily per row. */
export function Thumbnail({ url }: { url: string | null }) {
  return <EvidenceImage url={url} alt="Kanıt küçük resmi" className="thumb" />;
}
