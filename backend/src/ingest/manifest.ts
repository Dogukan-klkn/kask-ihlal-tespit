// Evidence manifest validation (PROJE.md 8.3). Pure; returns a typed manifest or throws
// ManifestError with a path to the offending field.
import { isValidPlate, normalizePlate, PLATE_COUNTRY, type PlateFormat } from '../common/plate.js';

export class ManifestError extends Error {}

export interface ManifestHead {
  label: 'helmet' | 'no_helmet';
  conf: number;
  bbox: [number, number, number, number];
  position: 'driver' | 'passenger' | null;
}

export interface ManifestRead {
  text: string;
  conf: number;
  frame_index: number | null;
}

export interface Manifest {
  event_id: string;
  violation_type: string;
  camera_id: string;
  occurred_at: Date;
  track_id: number;
  vehicle_class: string;
  vehicle_class_ratio: number;
  rider_count: number;
  violator_count: number;
  heads: ManifestHead[];
  decision: { window: number; positive_frames: number; mean_conf: number };
  plate: { status: 'READ' | 'UNREADABLE' | 'NO_PLATE'; text: string | null; consensus_conf: number | null; reads: ManifestRead[] };
  speed_kmh_estimate: number | null;
  model: Record<string, unknown>;
  files: { name: string; sha256: string }[];
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const SHA256 = /^[0-9a-f]{64}$/i;
// ISO 8601 with an explicit offset or Z, as in 8.3 ("2026-11-25T14:32:07.412+03:00").
const ISO_TS = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$/;
const MAX_LIST = 50;

type Obj = Record<string, unknown>;

function obj(v: unknown, path: string): Obj {
  if (typeof v !== 'object' || v === null || Array.isArray(v)) throw new ManifestError(`${path} must be an object`);
  return v as Obj;
}
function str(v: unknown, path: string, max = 200): string {
  if (typeof v !== 'string' || !v.length || v.length > max) throw new ManifestError(`${path} must be a non-empty string (max ${max})`);
  return v;
}
function int(v: unknown, path: string, min: number, max: number): number {
  if (typeof v !== 'number' || !Number.isInteger(v) || v < min || v > max) throw new ManifestError(`${path} must be an integer in [${min}, ${max}]`);
  return v;
}
function num(v: unknown, path: string, min: number, max: number): number {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < min || v > max) throw new ManifestError(`${path} must be a number in [${min}, ${max}]`);
  return v;
}
function list(v: unknown, path: string, max = MAX_LIST): unknown[] {
  if (!Array.isArray(v) || v.length > max) throw new ManifestError(`${path} must be an array (max ${max} items)`);
  return v;
}
function nullable<T>(v: unknown, f: (x: unknown) => T): T | null {
  return v === null || v === undefined ? null : f(v);
}

export function parseManifest(input: unknown, plateFormat: PlateFormat = 'TR'): Manifest {
  const m = obj(input, 'manifest');
  const event_id = str(m.event_id, 'event_id', 36);
  if (!UUID.test(event_id)) throw new ManifestError('event_id must be a UUID');
  const violation_type = str(m.violation_type, 'violation_type', 32);
  if (!/^[A-Z][A-Z_]*$/.test(violation_type)) throw new ManifestError('violation_type must be upper case, e.g. HELMET');
  const occurredRaw = str(m.occurred_at, 'occurred_at', 40);
  const occurred_at = new Date(occurredRaw);
  if (!ISO_TS.test(occurredRaw) || Number.isNaN(occurred_at.getTime())) {
    throw new ManifestError('occurred_at must be an ISO 8601 time with offset, e.g. 2026-11-25T14:32:07.412+03:00');
  }

  const rider_count = int(m.rider_count, 'rider_count', 0, 20);
  const violator_count = int(m.violator_count, 'violator_count', 0, 20);
  if (violator_count > rider_count) throw new ManifestError('violator_count cannot exceed rider_count');

  const heads = list(m.heads, 'heads').map((h, i) => {
    const o = obj(h, `heads[${i}]`);
    if (o.label !== 'helmet' && o.label !== 'no_helmet') throw new ManifestError(`heads[${i}].label must be helmet or no_helmet`);
    const bbox = list(o.bbox, `heads[${i}].bbox`, 4).map((x, j) => int(x, `heads[${i}].bbox[${j}]`, 0, 100_000));
    if (bbox.length !== 4) throw new ManifestError(`heads[${i}].bbox must have 4 integers`);
    const position = o.position ?? null;
    if (position !== null && position !== 'driver' && position !== 'passenger') throw new ManifestError(`heads[${i}].position must be driver, passenger or null`);
    return { label: o.label, conf: num(o.conf, `heads[${i}].conf`, 0, 1), bbox: bbox as ManifestHead['bbox'], position } as ManifestHead;
  });

  const d = obj(m.decision, 'decision');
  const decision = {
    window: int(d.window, 'decision.window', 1, 1000),
    positive_frames: int(d.positive_frames, 'decision.positive_frames', 0, 1000),
    mean_conf: num(d.mean_conf, 'decision.mean_conf', 0, 1),
  };

  const p = obj(m.plate, 'plate');
  if (p.status !== 'READ' && p.status !== 'UNREADABLE' && p.status !== 'NO_PLATE') throw new ManifestError('plate.status must be READ, UNREADABLE or NO_PLATE');
  const status: 'READ' | 'UNREADABLE' | 'NO_PLATE' = p.status;
  let text: string | null = null;
  if (status === 'READ') {
    const raw = str(p.text, 'plate.text', 32);
    text = normalizePlate(raw);
    if (!isValidPlate(text, plateFormat)) throw new ManifestError(`plate.text "${raw}" is not a valid ${PLATE_COUNTRY[plateFormat]} plate`);
  } else if (p.text !== null && p.text !== undefined) {
    // The system never fills in a plate it could not read (7.6).
    throw new ManifestError(`plate.text must be null when plate.status is ${status}`);
  }
  const reads = list(p.reads ?? [], 'plate.reads').map((r, i) => {
    const o = obj(r, `plate.reads[${i}]`);
    return {
      // An OCR read may be empty (nothing recognised), so "" is allowed here.
      text: typeof o.text === 'string' && o.text.length <= 32 ? o.text : str(o.text, `plate.reads[${i}].text`, 32),
      conf: num(o.conf, `plate.reads[${i}].conf`, 0, 1),
      frame_index: nullable(o.frame_index, (x) => int(x, `plate.reads[${i}].frame_index`, 0, 2 ** 31 - 1)),
    };
  });
  const plate = { status, text, consensus_conf: nullable(p.consensus_conf, (x) => num(x, 'plate.consensus_conf', 0, 1)), reads };

  const files = list(m.files, 'files', 10).map((f, i) => {
    const o = obj(f, `files[${i}]`);
    const sha = str(o.sha256, `files[${i}].sha256`, 64);
    if (!SHA256.test(sha)) throw new ManifestError(`files[${i}].sha256 must be 64 hex characters`);
    return { name: str(o.name, `files[${i}].name`, 64), sha256: sha.toLowerCase() };
  });

  return {
    event_id: event_id.toLowerCase(),
    violation_type,
    camera_id: str(m.camera_id, 'camera_id', 32),
    occurred_at,
    track_id: int(m.track_id, 'track_id', 0, 2 ** 31 - 1),
    vehicle_class: str(m.vehicle_class, 'vehicle_class', 32),
    vehicle_class_ratio: num(m.vehicle_class_ratio, 'vehicle_class_ratio', 0, 1),
    rider_count,
    violator_count,
    heads,
    decision,
    plate,
    speed_kmh_estimate: nullable(m.speed_kmh_estimate, (x) => num(x, 'speed_kmh_estimate', 0, 500)),
    model: m.model === undefined ? {} : obj(m.model, 'model'),
    files,
  };
}
