import { fakeJpeg, fakeMp4, samplePackage, sha } from '../../test/fixtures.js';
import type { Env } from '../config/env.js';
import { checkEvidence, EvidenceRejected, sniff, storagePrefix } from './evidence-files.js';

const env = { ingestMaxImageBytes: 1000, ingestMaxClipBytes: 2000 } as Env;

function uploads(files: Record<string, Buffer | undefined>): Record<string, Buffer[]> {
  return Object.fromEntries(Object.entries(files).filter(([, b]) => b).map(([k, b]) => [k, [b as Buffer]]));
}

function reason(fn: () => unknown): string {
  try {
    fn();
  } catch (e) {
    if (e instanceof EvidenceRejected) return e.reason;
    throw e;
  }
  throw new Error('expected EvidenceRejected');
}

describe('sniff', () => {
  it('detects JPEG and MP4 by signature only', () => {
    expect(sniff(fakeJpeg())).toBe('jpeg');
    expect(sniff(fakeMp4())).toBe('mp4');
    expect(sniff(Buffer.from('<html>'))).toBeNull();
    expect(sniff(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0, 0, 0, 0, 0, 0, 0, 0]))).toBeNull(); // PNG
    expect(sniff(Buffer.alloc(0))).toBeNull();
  });
});

describe('checkEvidence', () => {
  it('accepts a complete package and returns recomputed hashes', () => {
    const { manifest, files } = samplePackage();
    const out = checkEvidence(uploads(files), manifest.files, env);
    expect(out.map((u) => u.rule.kind)).toEqual(['ORIGINAL', 'ANNOTATED', 'PLATE', 'CLIP']);
    expect(out[0].sha256).toBe(sha(files.original));
  });

  it('accepts a package without the optional plate crop', () => {
    const { manifest, files } = samplePackage({ plate: false });
    expect(checkEvidence(uploads(files), manifest.files, env)).toHaveLength(3);
  });

  it('rejects a modified file (hash mismatch, FR-17)', () => {
    const { manifest, files } = samplePackage();
    const tampered = Buffer.from(files.original);
    tampered[10] ^= 1;
    expect(reason(() => checkEvidence(uploads({ ...files, original: tampered }), manifest.files, env))).toBe('hash_mismatch');
  });

  it('rejects content that does not match the expected type, whatever its name', () => {
    const { manifest, files } = samplePackage();
    const clipAsJpeg = fakeJpeg('c');
    const listed = manifest.files.map((f: any) => (f.name === 'clip.mp4' ? { ...f, sha256: sha(clipAsJpeg) } : f));
    expect(reason(() => checkEvidence(uploads({ ...files, clip: clipAsJpeg }), listed, env))).toBe('bad_file_type');
  });

  it('enforces the per-type size limits from config', () => {
    const { manifest, files } = samplePackage();
    const big = fakeJpeg('o', 1001);
    const listed = manifest.files.map((f: any) => (f.name === 'original.jpg' ? { ...f, sha256: sha(big) } : f));
    expect(reason(() => checkEvidence(uploads({ ...files, original: big }), listed, env))).toBe('file_too_large');
    // The clip has its own, larger limit.
    const clip = fakeMp4('c', 1500);
    const listed2 = manifest.files.map((f: any) => (f.name === 'clip.mp4' ? { ...f, sha256: sha(clip) } : f));
    expect(checkEvidence(uploads({ ...files, clip }), listed2, env)).toHaveLength(4);
  });

  it.each<[string, (p: ReturnType<typeof samplePackage>) => [Record<string, Buffer[]>, { name: string; sha256: string }[]], string]>([
    ['missing required file', ({ manifest, files }) => [uploads({ ...files, clip: undefined }), manifest.files], 'missing_file'],
    ['listed but not uploaded', ({ manifest, files }) => [uploads({ ...files, plate: undefined }), manifest.files], 'missing_file'],
    ['uploaded but not listed', ({ manifest, files }) => [uploads(files), manifest.files.filter((f: any) => f.name !== 'plate.jpg')], 'unlisted_file'],
    ['unknown field', ({ manifest, files }) => [{ ...uploads(files), evil: [fakeJpeg()] }, manifest.files], 'unexpected_field'],
    ['unknown manifest name', ({ manifest, files }) => [uploads(files), [...manifest.files, { name: '../x.jpg', sha256: 'a'.repeat(64) }]], 'unknown_manifest_file'],
    ['duplicate manifest entry', ({ manifest, files }) => [uploads(files), [...manifest.files, manifest.files[0]]], 'duplicate_manifest_file'],
    ['two files in one field', ({ manifest, files }) => [{ ...uploads(files), original: [files.original, files.original] }, manifest.files], 'duplicate_file'],
    ['empty file', ({ manifest, files }) => [{ ...uploads(files), original: [Buffer.alloc(0)] }, manifest.files.map((f: any) => (f.name === 'original.jpg' ? { ...f, sha256: sha(Buffer.alloc(0)) } : f))], 'empty_file'],
  ])('rejects: %s', (_name, build, expected) => {
    const [u, listed] = build(samplePackage());
    expect(reason(() => checkEvidence(u, listed, env))).toBe(expected);
  });
});

describe('storagePrefix', () => {
  it('builds the path from server-side values only (UTC date)', () => {
    expect(storagePrefix('CAM-01', new Date('2026-11-25T23:30:00+03:00'), 'e1', 'u1')).toBe('CAM-01/2026/11/25/e1/u1');
    expect(storagePrefix('CAM-01', new Date('2026-11-26T01:30:00+03:00'), 'e1', 'u1')).toBe('CAM-01/2026/11/25/e1/u1');
  });
});
