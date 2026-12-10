// Evidence file rules for ingest (PROJE.md 8.2, 8.4, decision 48). Pure functions: no I/O.
import { createHash } from 'node:crypto';
import type { EvidenceKind } from '../generated/prisma/enums.js';
import type { Env } from '../config/env.js';

export type FileType = 'jpeg' | 'mp4';

export interface FileRule {
  field: string; // multipart field name
  manifestName: string; // name in manifest.files
  kind: EvidenceKind;
  type: FileType;
  mime: string;
  ext: string;
  required: boolean;
  maxBytes: (env: Env) => number;
}

export const FILE_RULES: readonly FileRule[] = [
  { field: 'original', manifestName: 'original.jpg', kind: 'ORIGINAL', type: 'jpeg', mime: 'image/jpeg', ext: 'jpg', required: true, maxBytes: (e) => e.ingestMaxImageBytes },
  { field: 'annotated', manifestName: 'annotated.jpg', kind: 'ANNOTATED', type: 'jpeg', mime: 'image/jpeg', ext: 'jpg', required: true, maxBytes: (e) => e.ingestMaxImageBytes },
  { field: 'plate', manifestName: 'plate.jpg', kind: 'PLATE', type: 'jpeg', mime: 'image/jpeg', ext: 'jpg', required: false, maxBytes: (e) => e.ingestMaxImageBytes },
  { field: 'clip', manifestName: 'clip.mp4', kind: 'CLIP', type: 'mp4', mime: 'video/mp4', ext: 'mp4', required: true, maxBytes: (e) => e.ingestMaxClipBytes },
];

export const MANIFEST_FIELD = 'manifest';

/** Type check by content, never by the client's Content-Type or file name. */
export function sniff(buf: Buffer): FileType | null {
  if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return 'jpeg';
  // ISO base media file: [size:4]["ftyp"][major brand:4]...
  if (buf.length >= 12 && buf.toString('latin1', 4, 8) === 'ftyp') return 'mp4';
  return null;
}

export function sha256(buf: Buffer): string {
  return createHash('sha256').update(buf).digest('hex');
}

export interface UploadedEvidence {
  rule: FileRule;
  data: Buffer;
  sha256: string;
}

export class EvidenceRejected extends Error {
  constructor(
    message: string,
    readonly reason: string,
  ) {
    super(message);
  }
}

/**
 * Check uploaded files against the rules and the manifest's file list:
 * every required file present, nothing unknown or duplicated, size within limit, content type by
 * signature, and the SHA-256 recomputed and compared with the manifest (FR-17).
 */
export function checkEvidence(
  uploads: Record<string, Buffer[] | undefined>,
  manifestFiles: { name: string; sha256: string }[],
  env: Env,
): UploadedEvidence[] {
  const byField = new Map(FILE_RULES.map((r) => [r.field, r]));
  for (const field of Object.keys(uploads)) {
    if (!byField.has(field)) throw new EvidenceRejected(`unexpected file field "${field}"`, 'unexpected_field');
  }
  const declared = new Map<string, string>();
  for (const f of manifestFiles) {
    if (declared.has(f.name)) throw new EvidenceRejected(`file "${f.name}" listed twice in manifest`, 'duplicate_manifest_file');
    declared.set(f.name, f.sha256);
  }
  const known = new Set(FILE_RULES.map((r) => r.manifestName));
  for (const name of declared.keys()) {
    if (!known.has(name)) throw new EvidenceRejected(`manifest lists unknown file "${name}"`, 'unknown_manifest_file');
  }

  const out: UploadedEvidence[] = [];
  for (const rule of FILE_RULES) {
    const parts = uploads[rule.field] ?? [];
    if (parts.length > 1) throw new EvidenceRejected(`more than one "${rule.field}" file`, 'duplicate_file');
    const data = parts[0];
    const expected = declared.get(rule.manifestName);
    if (!data) {
      if (rule.required) throw new EvidenceRejected(`missing required file "${rule.field}"`, 'missing_file');
      if (expected) throw new EvidenceRejected(`manifest lists "${rule.manifestName}" but it was not uploaded`, 'missing_file');
      continue;
    }
    if (!expected) throw new EvidenceRejected(`"${rule.field}" uploaded but not listed in manifest`, 'unlisted_file');
    if (data.length === 0) throw new EvidenceRejected(`"${rule.field}" is empty`, 'empty_file');
    if (data.length > rule.maxBytes(env)) {
      throw new EvidenceRejected(`"${rule.field}" is ${data.length} bytes, limit ${rule.maxBytes(env)}`, 'file_too_large');
    }
    if (sniff(data) !== rule.type) throw new EvidenceRejected(`"${rule.field}" is not a valid ${rule.type.toUpperCase()} file`, 'bad_file_type');
    const actual = sha256(data);
    if (actual !== expected.toLowerCase()) {
      throw new EvidenceRejected(`SHA-256 mismatch for "${rule.manifestName}"`, 'hash_mismatch');
    }
    out.push({ rule, data, sha256: actual });
  }
  return out;
}

/** Server-generated storage key prefix; the client's file names never become paths (decision 48). */
export function storagePrefix(cameraId: string, occurredAt: Date, eventId: string, uploadId: string): string {
  const y = occurredAt.getUTCFullYear().toString();
  const m = String(occurredAt.getUTCMonth() + 1).padStart(2, '0');
  const d = String(occurredAt.getUTCDate()).padStart(2, '0');
  return [cameraId, y, m, d, eventId, uploadId].join('/');
}
