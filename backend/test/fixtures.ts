// Sample evidence package (PROJE.md 8.3 / 8.4) shared by unit and e2e tests.
import { createHash, randomUUID } from 'node:crypto';

/** Smallest buffers that pass the signature checks: JPEG SOI marker, MP4 "ftyp" box. */
export function fakeJpeg(seed = 'x', size = 64): Buffer {
  const b = Buffer.alloc(size, seed);
  b[0] = 0xff;
  b[1] = 0xd8;
  b[2] = 0xff;
  return b;
}
export function fakeMp4(seed = 'x', size = 128): Buffer {
  const b = Buffer.alloc(size, seed);
  b.writeUInt32BE(24, 0);
  b.write('ftypisom', 4, 'latin1');
  return b;
}

export const sha = (b: Buffer) => createHash('sha256').update(b).digest('hex');

export interface SamplePackage {
  manifest: Record<string, any>;
  files: { original: Buffer; annotated: Buffer; plate?: Buffer; clip: Buffer };
}

/** A valid package; pass overrides for the manifest and a flag to leave out the plate crop. */
export function samplePackage(opts: { cameraId?: string; plate?: boolean; manifest?: Record<string, unknown> } = {}): SamplePackage {
  const withPlate = opts.plate ?? true;
  const files = {
    original: fakeJpeg('o'),
    annotated: fakeJpeg('a'),
    ...(withPlate ? { plate: fakeJpeg('p') } : {}),
    clip: fakeMp4('c'),
  };
  const listed = [
    { name: 'original.jpg', sha256: sha(files.original) },
    { name: 'annotated.jpg', sha256: sha(files.annotated) },
    ...(files.plate ? [{ name: 'plate.jpg', sha256: sha(files.plate) }] : []),
    { name: 'clip.mp4', sha256: sha(files.clip) },
  ];
  const manifest: Record<string, any> = {
    event_id: randomUUID(),
    violation_type: 'HELMET',
    camera_id: opts.cameraId ?? 'CAM-01',
    occurred_at: '2026-11-25T14:32:07.412+03:00',
    track_id: 1842,
    vehicle_class: 'motorcycle',
    vehicle_class_ratio: 0.93,
    rider_count: 2,
    violator_count: 1,
    heads: [
      { label: 'no_helmet', conf: 0.81, bbox: [612, 240, 668, 302], position: 'driver' },
      { label: 'helmet', conf: 0.77, bbox: [640, 255, 690, 310], position: 'passenger' },
    ],
    decision: { window: 15, positive_frames: 11, mean_conf: 0.74 },
    plate: {
      status: 'READ',
      text: '34ABC123',
      consensus_conf: 0.88,
      reads: [
        { text: '34ABC123', conf: 0.91, frame_index: 3 },
        { text: '34ABC128', conf: 0.62, frame_index: 7 },
        { text: '', conf: 0.1, frame_index: 9 },
      ],
    },
    speed_kmh_estimate: null,
    model: { detector: 'yolo26s-helmet6-v1', ocr: 'paddleocr-x' },
    files: listed,
    ...opts.manifest,
  };
  return { manifest, files };
}
