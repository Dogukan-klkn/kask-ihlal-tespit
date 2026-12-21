// F4 acceptance (PLAN.md): ingest, idempotency, tamper rejection, evidence access, review,
// soft delete, search, statistics, retention, camera status and Socket.IO events.
import { INestApplication } from '@nestjs/common';
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { io, type Socket } from 'socket.io-client';
import request from 'supertest';
import { hashPassword } from '../src/auth/password.js';
import { CameraStatusService } from '../src/cameras/camera-status.service.js';
import { ENV, type Env } from '../src/config/env.js';
import { PrismaService } from '../src/prisma/prisma.service.js';
import { RetentionService } from '../src/retention/retention.service.js';
import { createTestApp, E2E_STORAGE, resetState } from './e2e-app.js';
import { fakeJpeg, samplePackage, sha, type SamplePackage } from './fixtures.js';

const PASSWORD = 'test-password-1';
let app: INestApplication;
let prisma: PrismaService;
let baseUrl: string;
const auth: Record<'ADMIN' | 'OPERATOR' | 'AUDITOR', string> = { ADMIN: '', OPERATOR: '', AUDITOR: '' };
const key: Record<string, string> = {};
const api = () => request(app.getHttpServer());

/** multipart/form-data as the edge sends it (8.4). */
function send(pkg: SamplePackage, cameraKey = key['CAM-01'], opts: { manifestText?: string; filename?: string } = {}) {
  const req = api().post('/api/v1/ingest/violations').set('X-Camera-Key', cameraKey);
  req.field('manifest', opts.manifestText ?? JSON.stringify(pkg.manifest));
  for (const [field, buf] of Object.entries(pkg.files)) {
    if (buf) req.attach(field, buf, { filename: opts.filename ?? `${field}.bin`, contentType: 'application/octet-stream' });
  }
  return req;
}

async function lastAudit(action: string) {
  return prisma.auditLog.findFirst({ where: { action }, orderBy: { id: 'desc' } });
}

function connect(token: string): Promise<{ socket: Socket; ok: boolean }> {
  return new Promise((resolve) => {
    const socket = io(baseUrl, { auth: { token }, transports: ['websocket'], reconnection: false });
    // A rejected client gets "error" then a server-side disconnect; an accepted one stays connected.
    const timer = setTimeout(() => resolve({ socket, ok: socket.connected }), 400);
    socket.on('disconnect', () => {
      clearTimeout(timer);
      resolve({ socket, ok: false });
    });
    socket.on('connect_error', () => {
      clearTimeout(timer);
      resolve({ socket, ok: false });
    });
  });
}

function nextEvent<T>(socket: Socket, event: string, ms = 3000): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`no ${event} within ${ms} ms`)), ms);
    socket.once(event, (payload: T) => {
      clearTimeout(timer);
      resolve(payload);
    });
  });
}

beforeAll(async () => {
  app = await createTestApp();
  await resetState(app);
  await app.listen(0);
  baseUrl = await app.getUrl();
  prisma = app.get(PrismaService);

  const passwordHash = await hashPassword(PASSWORD, 4);
  for (const role of ['ADMIN', 'OPERATOR', 'AUDITOR'] as const) {
    await prisma.user.create({ data: { email: `${role.toLowerCase()}@f4.io`, fullName: role, role, passwordHash } });
    const res = await api().post('/api/v1/auth/login').send({ email: `${role.toLowerCase()}@f4.io`, password: PASSWORD });
    auth[role] = `Bearer ${res.body.accessToken}`;
  }
  for (const id of ['CAM-01', 'CAM-02']) {
    const res = await api().post('/api/v1/cameras').set('Authorization', auth.ADMIN).send({ id, name: id });
    key[id] = res.body.apiKey;
  }
});

afterAll(async () => {
  await app?.close();
});

describe('ingest (8.4, FR-17, FR-19, decision 48)', () => {
  const pkg = samplePackage();

  it('a valid package creates the record, its files and an audit entry', async () => {
    const res = await send(pkg);
    expect(res.status).toBe(201);
    expect(res.body).toEqual({ id: pkg.manifest.event_id, status: 'created' });

    const v = await prisma.violation.findUniqueOrThrow({
      where: { id: pkg.manifest.event_id },
      include: { riders: true, ocrReads: true, files: true },
    });
    expect(v).toMatchObject({ cameraId: 'CAM-01', plateText: '34ABC123', plateStatus: 'READ', reviewStatus: 'PENDING', confirmedPlate: null, riderCount: 2, violatorCount: 1 });
    expect(v.riders).toHaveLength(2);
    expect(v.ocrReads).toHaveLength(3);
    expect(v.files.map((f) => f.kind).sort()).toEqual(['ANNOTATED', 'CLIP', 'MANIFEST', 'ORIGINAL', 'PLATE']);
    for (const f of v.files) {
      // Server-generated path: <camera>/<yyyy>/<mm>/<dd>/<event_id>/<upload>/<kind>.<ext>
      expect(f.storagePath).toMatch(new RegExp(`^CAM-01/2026/11/25/${v.id}/[0-9a-f-]{36}/[a-z]+\\.(jpg|mp4|json)$`));
      expect(existsSync(join(E2E_STORAGE, f.storagePath))).toBe(true);
    }
    const original = v.files.find((f) => f.kind === 'ORIGINAL')!;
    expect(original.sha256).toBe(sha(pkg.files.original));
    expect(await lastAudit('VIOLATION_INGESTED')).toMatchObject({ actorType: 'CAMERA', entityId: v.id });
  });

  it('a resend of the same event_id creates nothing new (idempotent)', async () => {
    const before = { v: await prisma.violation.count(), f: await prisma.evidenceFile.count() };
    const res = await send(pkg);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ id: pkg.manifest.event_id, status: 'duplicate' });
    expect(await prisma.violation.count()).toBe(before.v);
    expect(await prisma.evidenceFile.count()).toBe(before.f);
  });

  it('a modified file is rejected and audited, nothing is stored', async () => {
    const p = samplePackage();
    p.files.original = Buffer.from(p.files.original);
    p.files.original[20] ^= 0xff;
    const res = await send(p);
    expect(res.status).toBe(400);
    expect(res.body.message).toMatch(/SHA-256 mismatch/);
    expect(await prisma.violation.findUnique({ where: { id: p.manifest.event_id } })).toBeNull();
    expect((await lastAudit('VIOLATION_INGEST_REJECTED'))?.details).toMatchObject({ reason: 'hash_mismatch', eventId: p.manifest.event_id });
    expect(readdirSync(join(E2E_STORAGE, 'CAM-01/2026/11/25'))).toEqual([pkg.manifest.event_id]);
  });

  it('a tampered resend of a known event is still rejected (files checked before idempotency)', async () => {
    const p: SamplePackage = { manifest: pkg.manifest, files: { ...pkg.files, clip: Buffer.from(pkg.files.clip).fill(1, 50) } };
    expect((await send(p)).status).toBe(400);
  });

  it('the manifest must belong to the camera of the key', async () => {
    const res = await send(samplePackage({ cameraId: 'CAM-01' }), key['CAM-02']);
    expect(res.status).toBe(403);
    expect((await lastAudit('VIOLATION_INGEST_REJECTED'))?.details).toMatchObject({ reason: 'camera_mismatch' });
  });

  it('an event_id already used by another camera is a conflict', async () => {
    const p = samplePackage({ cameraId: 'CAM-02', manifest: { event_id: pkg.manifest.event_id } });
    expect((await send(p, key['CAM-02'])).status).toBe(409);
  });

  it('wrong content type, missing file, invalid manifest and bad key are refused', async () => {
    const wrongType = samplePackage();
    wrongType.files.clip = fakeJpeg('c');
    wrongType.manifest.files = wrongType.manifest.files.map((f: any) => (f.name === 'clip.mp4' ? { ...f, sha256: sha(wrongType.files.clip) } : f));
    expect((await send(wrongType)).body.message).toMatch(/not a valid MP4/);

    const missing = samplePackage();
    delete (missing.files as any).clip;
    expect((await send(missing)).body.message).toMatch(/missing required file "clip"/);

    expect((await send(samplePackage(), key['CAM-01'], { manifestText: '{"event_id":' })).status).toBe(400);
    expect((await send(samplePackage(), 'ck_wrong')).status).toBe(401);
    expect((await api().post('/api/v1/ingest/violations').set('Authorization', auth.ADMIN)).status).toBe(401);
  });

  it('files over the configured image limit are refused', async () => {
    const env = app.get<Env>(ENV);
    const big = samplePackage();
    big.files.original = fakeJpeg('o', env.ingestMaxImageBytes + 1);
    big.manifest.files = big.manifest.files.map((f: any) => (f.name === 'original.jpg' ? { ...f, sha256: sha(big.files.original) } : f));
    const res = await send(big);
    expect(res.status).toBe(400);
    expect(res.body.message).toMatch(/limit/);
  });

  it('a client file name never becomes a path', async () => {
    const p = samplePackage();
    const res = await send(p, key['CAM-01'], { filename: '../../../../evil.jpg' });
    expect(res.status).toBe(201);
    const files = await prisma.evidenceFile.findMany({ where: { violationId: p.manifest.event_id } });
    expect(files.every((f) => !f.storagePath.includes('evil') && !f.storagePath.includes('..'))).toBe(true);
    expect(existsSync(join(E2E_STORAGE, '..', 'evil.jpg'))).toBe(false);
  });

  it('UNREADABLE / NO_PLATE plates are queued for manual review (FR-14)', async () => {
    const p = samplePackage({ plate: false, manifest: { plate: { status: 'UNREADABLE', text: null, consensus_conf: 0.4, reads: [] } } });
    expect((await send(p)).status).toBe(201);
    expect(await prisma.violation.findUniqueOrThrow({ where: { id: p.manifest.event_id } })).toMatchObject({ plateText: null, reviewStatus: 'PENDING' });
  });
});

describe('heartbeat and camera status (FR-34)', () => {
  it('sets the camera ONLINE and stores absolute hourly counts', async () => {
    const hb = (counts: object[]) => api().post('/api/v1/ingest/heartbeat').set('X-Camera-Key', key['CAM-01']).send({ fps: 14.5, counts });
    const bucket = '2026-11-25T11:00:00.000Z';
    expect((await hb([{ bucket_start: bucket, motorcycle_count: 10, bicycle_count: 2 }])).status).toBe(200);
    expect((await hb([{ bucket_start: bucket, motorcycle_count: 12, bicycle_count: 2 }])).status).toBe(200);
    const rows = await prisma.trafficCount.findMany({ where: { cameraId: 'CAM-01' } });
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ motorcycleCount: 12, bicycleCount: 2 });
    expect((await prisma.camera.findUniqueOrThrow({ where: { id: 'CAM-01' } })).status).toBe('ONLINE');
    expect((await hb([{ bucket_start: '2026-11-25T11:30:00Z', motorcycle_count: 1, bicycle_count: 0 }])).status).toBe(400);
  });

  it('the sweep marks a silent camera OFFLINE after CAMERA_OFFLINE_AFTER_SECONDS', async () => {
    const env = app.get<Env>(ENV);
    const sweeper = app.get(CameraStatusService);
    expect(await sweeper.sweep(new Date())).toEqual([]);
    const later = new Date(Date.now() + (env.cameraOfflineAfterSeconds + 1) * 1000);
    expect(await sweeper.sweep(later)).toEqual(['CAM-01']);
    expect((await prisma.camera.findUniqueOrThrow({ where: { id: 'CAM-01' } })).status).toBe('OFFLINE');
  });
});

describe('live camera list (decision 53)', () => {
  it('Operator gets the read-only fields only', async () => {
    const res = await api().get('/api/v1/cameras/live').set('Authorization', auth.OPERATOR);
    expect(res.status).toBe(200);
    expect(res.body.map((c: any) => c.id)).toEqual(['CAM-01', 'CAM-02']);
    expect(Object.keys(res.body[0]).sort()).toEqual(['id', 'lastSeenAt', 'location', 'name', 'status', 'streamUrl']);
    expect((await api().get('/api/v1/cameras/live').set('Authorization', auth.AUDITOR)).status).toBe(403);
  });
});

describe('violations API (9.3, FR-23, FR-24, FR-26)', () => {
  let id: string;
  beforeAll(async () => {
    const p = samplePackage({ manifest: { occurred_at: '2026-11-24T09:15:00+03:00', plate: { status: 'READ', text: '06 YZ 4321', consensus_conf: 0.9, reads: [] } } });
    id = p.manifest.event_id;
    await send(p);
  });

  it('lists with filters, newest first, without storage paths', async () => {
    const pending = await api().get('/api/v1/violations?reviewStatus=PENDING&pageSize=100').set('Authorization', auth.OPERATOR);
    expect(pending.status).toBe(200);
    expect(pending.body.items.find((v: any) => v.id === id)).toMatchObject({
      plateText: '06YZ4321', confirmedPlate: null, needsManualReview: true, thumbnailUrl: expect.stringMatching(/^\/api\/v1\/evidence\//),
    });
    expect(pending.body.items.every((v: any) => v.needsManualReview)).toBe(true);
    // The plate filter only matches confirmed plates (decision 81).
    expect((await api().get('/api/v1/violations?plate=06yz4321').set('Authorization', auth.OPERATOR)).body.total).toBe(0);
    const all = await api().get('/api/v1/violations?pageSize=100').set('Authorization', auth.ADMIN);
    const times: string[] = all.body.items.map((v: any) => v.occurredAt);
    expect([...times].sort((a, b) => b.localeCompare(a))).toEqual(times);
    expect(JSON.stringify(all.body)).not.toMatch(/storagePath|CAM-01\/2026/);
    const queue = await api().get('/api/v1/violations?reviewStatus=PENDING&order=asc&pageSize=100').set('Authorization', auth.OPERATOR);
    const asc: string[] = queue.body.items.map((v: any) => v.occurredAt);
    expect([...asc].sort((a, b) => a.localeCompare(b))).toEqual(asc);
    expect((await api().get('/api/v1/violations?order=sideways').set('Authorization', auth.OPERATOR)).status).toBe(400);
  });

  it('detail is audited; Auditor cannot read violations', async () => {
    const res = await api().get(`/api/v1/violations/${id}`).set('Authorization', auth.OPERATOR);
    expect(res.status).toBe(200);
    expect(res.body.files).toHaveLength(5);
    expect(res.body.files[0].url).toMatch(/^\/api\/v1\/evidence\/[0-9a-f-]{36}$/);
    expect(JSON.stringify(res.body)).not.toMatch(/storagePath/);
    expect(await lastAudit('VIOLATION_VIEWED')).toMatchObject({ entityId: id });
    expect((await api().get(`/api/v1/violations/${id}`).set('Authorization', auth.AUDITOR)).status).toBe(403);
    expect((await api().get('/api/v1/violations').set('Authorization', auth.AUDITOR)).status).toBe(403);
  });

  it('Admin and Operator review; the OCR suggestion is kept and the confirmed plate stored apart (decisions 74, 80)', async () => {
    const review = (role: keyof typeof auth, body: object) => api().patch(`/api/v1/violations/${id}/review`).set('Authorization', auth[role]).send(body);
    expect((await review('AUDITOR', { decision: 'CONFIRMED' })).status).toBe(403);
    expect((await review('ADMIN', { decision: 'CONFIRMED', plateText: 'XX' })).status).toBe(400);
    expect((await review('ADMIN', { decision: 'CONFIRMED', plateText: '06XY4321' })).status).toBe(400); // X is not a plate letter
    expect((await review('ADMIN', { decision: 'REJECTED', plateText: '06YZ4321' })).status).toBe(400);
    expect((await review('ADMIN', { decision: 'NONE' })).status).toBe(400);

    const res = await review('OPERATOR', { decision: 'CONFIRMED', plateText: '06 yz 4322', note: 'checked' });
    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({ reviewStatus: 'CONFIRMED', plateText: '06YZ4321', confirmedPlate: '06YZ4322', plateSource: 'OFFICER_CORRECTED', reviewNote: 'checked' });
    expect((await lastAudit('VIOLATION_REVIEWED'))?.details).toMatchObject({
      decision: 'CONFIRMED', ocrSuggestion: '06YZ4321', confirmedPlate: '06YZ4322', plateSource: 'OFFICER_CORRECTED',
    });
    const list = await api().get('/api/v1/violations?plate=06yz4322').set('Authorization', auth.OPERATOR);
    expect(list.body.items).toEqual([expect.objectContaining({ id, needsManualReview: false })]);

    // Accepting the suggestion as it is.
    expect((await review('ADMIN', { decision: 'CONFIRMED' })).body).toMatchObject({ confirmedPlate: '06YZ4321', plateSource: 'OCR_ACCEPTED' });
    // A violation whose plate nobody can read, and a rejection, clear the confirmed plate.
    expect((await review('ADMIN', { decision: 'PLATE_UNIDENTIFIED' })).body).toMatchObject({ reviewStatus: 'PLATE_UNIDENTIFIED', confirmedPlate: null, plateSource: null });
    expect((await review('ADMIN', { decision: 'REJECTED', note: 'not a rider' })).body).toMatchObject({ reviewStatus: 'REJECTED', confirmedPlate: null, plateText: '06YZ4321' });
  });

  it('without an OCR suggestion the officer must type the plate (decision 74)', async () => {
    const p = samplePackage({ plate: false, manifest: { occurred_at: '2026-11-24T09:20:00+03:00', plate: { status: 'NO_PLATE', text: null, consensus_conf: null, reads: [] } } });
    await send(p);
    const url = `/api/v1/violations/${p.manifest.event_id}/review`;
    expect((await api().patch(url).set('Authorization', auth.OPERATOR).send({ decision: 'CONFIRMED' })).status).toBe(400);
    const res = await api().patch(url).set('Authorization', auth.OPERATOR).send({ decision: 'CONFIRMED', plateText: '35 b 7788' });
    expect(res.body).toMatchObject({ plateText: null, confirmedPlate: '35B7788', plateSource: 'OFFICER_ENTERED' });
  });
});

describe('evidence access (decision 50, FR-27)', () => {
  let original: { id: string };
  let clip: { id: string };
  beforeAll(async () => {
    const files = await prisma.evidenceFile.findMany({ where: { violation: { plateText: '34ABC123' } }, orderBy: { createdAt: 'asc' } });
    original = files.find((f) => f.kind === 'ORIGINAL')!;
    clip = files.find((f) => f.kind === 'CLIP')!;
  });

  it('streams the file to Admin/Operator with no-store headers and audits it', async () => {
    const res = await api().get(`/api/v1/evidence/${original.id}`).set('Authorization', auth.OPERATOR).buffer(true).parse((r, cb) => {
      const chunks: Buffer[] = [];
      r.on('data', (c: Buffer) => chunks.push(c));
      r.on('end', () => cb(null, Buffer.concat(chunks)));
    });
    expect(res.status).toBe(200);
    expect(res.headers['content-type']).toBe('image/jpeg');
    expect(res.headers['cache-control']).toMatch(/no-store/);
    expect(res.headers['x-content-type-options']).toBe('nosniff');
    expect(sha(res.body as Buffer)).toBe((await prisma.evidenceFile.findUniqueOrThrow({ where: { id: original.id } })).sha256);
    expect(await lastAudit('EVIDENCE_ACCESSED')).toMatchObject({ entityId: original.id });
  });

  it('supports Range for video; only the opening request is audited', async () => {
    const before = await prisma.auditLog.count({ where: { action: 'EVIDENCE_ACCESSED' } });
    const first = await api().get(`/api/v1/evidence/${clip.id}`).set('Authorization', auth.OPERATOR).set('Range', 'bytes=0-9');
    expect(first.status).toBe(206);
    expect(first.headers['content-range']).toBe('bytes 0-9/128');
    const next = await api().get(`/api/v1/evidence/${clip.id}`).set('Authorization', auth.OPERATOR).set('Range', 'bytes=10-');
    expect(next.status).toBe(206);
    expect((await api().get(`/api/v1/evidence/${clip.id}`).set('Authorization', auth.OPERATOR).set('Range', 'bytes=500-')).status).toBe(416);
    expect(await prisma.auditLog.count({ where: { action: 'EVIDENCE_ACCESSED' } })).toBe(before + 1);
  });

  it('needs a token and the right role', async () => {
    expect((await api().get(`/api/v1/evidence/${original.id}`)).status).toBe(401);
    expect((await api().get(`/api/v1/evidence/${original.id}`).set('Authorization', auth.AUDITOR)).status).toBe(403);
    expect((await api().get('/api/v1/evidence/not-a-uuid').set('Authorization', auth.ADMIN)).status).toBe(400);
  });

  it('is never served statically', async () => {
    const f = await prisma.evidenceFile.findUniqueOrThrow({ where: { id: original.id } });
    for (const path of [`/${f.storagePath}`, `/storage/${f.storagePath}`, `/evidence/${f.storagePath}`, `/api/v1/storage/${f.storagePath}`, `/storage/evidence/${f.storagePath}`]) {
      const res = await api().get(path).set('Authorization', auth.ADMIN);
      expect(res.status).toBe(404);
    }
  });

  it('verify recomputes the hash (Admin/Auditor) and detects tampering on disk', async () => {
    const ok = await api().get(`/api/v1/evidence/${original.id}/verify`).set('Authorization', auth.AUDITOR);
    expect(ok.status).toBe(200);
    expect(ok.body).toMatchObject({ match: true, purged: false });
    expect((await api().get(`/api/v1/evidence/${original.id}/verify`).set('Authorization', auth.OPERATOR)).status).toBe(403);

    const f = await prisma.evidenceFile.findUniqueOrThrow({ where: { id: original.id } });
    const { writeFileSync, readFileSync } = await import('node:fs');
    const path = join(E2E_STORAGE, f.storagePath);
    const saved = readFileSync(path);
    writeFileSync(path, Buffer.concat([saved, Buffer.from('x')]));
    const bad = await api().get(`/api/v1/evidence/${original.id}/verify`).set('Authorization', auth.ADMIN);
    expect(bad.body).toMatchObject({ match: false });
    writeFileSync(path, saved);
    expect(await lastAudit('EVIDENCE_VERIFIED')).toMatchObject({ entityId: original.id });
  });
});

describe('plate search and statistics (FR-32, FR-33)', () => {
  // Violations of 2026-11-25 (fixture default): one confirmed as read, one plate unidentified, one rejected.
  let day: { id: string; plateStatus: string }[];
  const review = (vid: string, body: object) => api().patch(`/api/v1/violations/${vid}/review`).set('Authorization', auth.ADMIN).send(body);
  beforeAll(async () => {
    day = await prisma.violation.findMany({
      where: { deletedAt: null, occurredAt: { gte: new Date('2026-11-25T00:00:00Z'), lte: new Date('2026-11-25T23:59:59Z') } },
      select: { id: true, plateStatus: true }, orderBy: { createdAt: 'asc' },
    });
  });

  it('search finds only confirmed plates, normalises the query and matches by prefix (decision 81)', async () => {
    const search = () => api().get('/api/v1/search/plates?q=34 abc').set('Authorization', auth.OPERATOR);
    expect((await search()).body.items).toHaveLength(0); // still OCR suggestions
    const read = day.find((v) => v.plateStatus === 'READ')!;
    expect((await review(read.id, { decision: 'CONFIRMED' })).status).toBe(200);
    const res = await search();
    expect(res.status).toBe(200);
    expect(res.body.query).toBe('34ABC');
    expect(res.body.items).toEqual([expect.objectContaining({ id: read.id, confirmedPlate: '34ABC123', plateSource: 'OCR_ACCEPTED' })]);
    expect((await api().get('/api/v1/search/plates?q=3').set('Authorization', auth.OPERATOR)).status).toBe(400);
    expect((await api().get('/api/v1/search/plates?q=34').set('Authorization', auth.AUDITOR)).status).toBe(403);
  });

  it('statistics are open to every role and count traffic and violations', async () => {
    const q = 'from=2026-11-25T00:00:00Z&to=2026-11-25T23:59:59Z';
    const confirmed = day.find((v) => v.plateStatus === 'READ')!;
    const others = day.filter((v) => v !== confirmed);
    expect(others.length).toBeGreaterThanOrEqual(2);
    await review(others[0].id, { decision: 'PLATE_UNIDENTIFIED' });
    await review(others[1].id, { decision: 'REJECTED' });
    const res = await api().get(`/api/v1/stats/summary?${q}`).set('Authorization', auth.AUDITOR);
    expect(res.status).toBe(200);
    const read = day.filter((v) => v.plateStatus === 'READ').length;
    expect(res.body).toMatchObject({
      motorcycleCount: 12, bicycleCount: 2, timezone: 'Europe/Istanbul',
      totalViolations: 2, plateUnidentified: 1, rejectedViolations: 1,
      detectedViolations: day.length, pendingReview: day.length - 3,
      ocrReadRate: expect.closeTo(read / day.length, 4),
      // reviewed READ suggestions: the confirmed one plus the READ ones among the two others; one accepted unchanged
      ocrAcceptedRate: expect.closeTo(1 / (1 + others.slice(0, 2).filter((v) => v.plateStatus === 'READ').length), 4),
    });
    expect(res.body.violationRate).toBeCloseTo(2 / 12, 4);
    const hours = await api().get(`/api/v1/stats/by-hour?${q}`).set('Authorization', auth.AUDITOR);
    expect(hours.body.hours).toHaveLength(24);
    expect(hours.body.hours[14].count).toBe(res.body.totalViolations); // 14:32 Istanbul time
    const cams = await api().get(`/api/v1/stats/by-camera?${q}`).set('Authorization', auth.OPERATOR);
    expect(cams.body.cameras.find((c: any) => c.cameraId === 'CAM-01')).toMatchObject({ motorcycleCount: 12 });
    expect((await api().get('/api/v1/stats/summary?from=2026-11-26&to=2026-11-25').set('Authorization', auth.ADMIN)).status).toBe(400);
  });
});

describe('Socket.IO (9.4)', () => {
  it('an operator receives violation:new; auditors and anonymous clients are refused', async () => {
    const op = await connect(auth.OPERATOR.slice(7));
    expect(op.ok).toBe(true);
    const anon = await connect('');
    expect(anon.ok).toBe(false);
    const auditor = await connect(auth.AUDITOR.slice(7));
    expect(auditor.ok).toBe(false);

    const event = nextEvent<any>(op.socket, 'violation:new');
    const p = samplePackage();
    expect((await send(p)).status).toBe(201);
    const payload = await event;
    expect(payload).toMatchObject({ id: p.manifest.event_id, cameraId: 'CAM-01', plateText: '34ABC123', thumbnailUrl: expect.any(String) });
    expect(JSON.stringify(payload)).not.toMatch(/storagePath|base64/);
    for (const s of [op, anon, auditor]) s.socket.close();
  });

  it('a client subscribed to another camera does not get its events', async () => {
    const op = await connect(auth.OPERATOR.slice(7));
    const ack = await op.socket.emitWithAck('subscribe', { rooms: ['camera:CAM-02'] });
    expect(ack).toEqual({ ok: true, rooms: ['camera:CAM-02'] });
    const seen: string[] = [];
    op.socket.on('violation:new', (v: { cameraId: string }) => seen.push(v.cameraId));
    expect((await send(samplePackage())).status).toBe(201);
    const second = nextEvent<any>(op.socket, 'violation:new');
    expect((await send(samplePackage({ cameraId: 'CAM-02' }), key['CAM-02'])).status).toBe(201);
    await second;
    expect(seen).toEqual(['CAM-02']); // the CAM-01 event never arrived
    op.socket.close();
  });
});

describe('soft delete and retention (FR-23, FR-25, 9.5, 9.6)', () => {
  it('soft delete needs a reason, hides the violation and its evidence, keeps the row', async () => {
    const p = samplePackage();
    await send(p);
    const id = p.manifest.event_id;
    const fileId = (await prisma.evidenceFile.findFirstOrThrow({ where: { violationId: id, kind: 'ORIGINAL' } })).id;
    expect((await api().delete(`/api/v1/violations/${id}`).set('Authorization', auth.ADMIN).send({ reason: 'x' })).status).toBe(400);
    expect((await api().delete(`/api/v1/violations/${id}`).set('Authorization', auth.OPERATOR).send({ reason: 'duplicate entry' })).status).toBe(403);
    const res = await api().delete(`/api/v1/violations/${id}`).set('Authorization', auth.ADMIN).send({ reason: 'duplicate entry' });
    expect(res.status).toBe(200);
    expect((await api().get(`/api/v1/violations/${id}`).set('Authorization', auth.ADMIN)).status).toBe(404);
    expect((await api().get(`/api/v1/evidence/${fileId}`).set('Authorization', auth.ADMIN)).status).toBe(404);
    const list = await api().get('/api/v1/violations?pageSize=100').set('Authorization', auth.ADMIN);
    expect(list.body.items.map((v: any) => v.id)).not.toContain(id);
    expect(await prisma.violation.findUniqueOrThrow({ where: { id } })).toMatchObject({ deleteReason: 'duplicate entry', deletedAt: expect.any(Date) });
    expect((await lastAudit('VIOLATION_DELETED'))?.details).toMatchObject({ reason: 'duplicate entry' });
  });

  it('purge_files removes evidence of old violations, keeps metadata; served files then answer 410', async () => {
    const env = app.get<Env>(ENV);
    const old = samplePackage({ manifest: { occurred_at: '2026-01-01T10:00:00Z' } });
    await send(old);
    const fresh = samplePackage({ manifest: { occurred_at: new Date().toISOString() } });
    await send(fresh);
    const retention = app.get(RetentionService);
    const report = await retention.run(new Date());
    expect(report.mode).toBe(env.retentionMode);
    expect(report.errors).toBe(0);

    const oldFiles = await prisma.evidenceFile.findMany({ where: { violationId: old.manifest.event_id } });
    expect(oldFiles.every((f) => f.purgedAt)).toBe(true);
    expect(oldFiles.some((f) => existsSync(join(E2E_STORAGE, f.storagePath)))).toBe(false);
    expect(await prisma.violation.findUniqueOrThrow({ where: { id: old.manifest.event_id } })).toMatchObject({ plateText: '34ABC123' });
    const freshFiles = await prisma.evidenceFile.findMany({ where: { violationId: fresh.manifest.event_id } });
    expect(freshFiles.every((f) => !f.purgedAt && existsSync(join(E2E_STORAGE, f.storagePath)))).toBe(true);

    expect((await api().get(`/api/v1/evidence/${oldFiles[0].id}`).set('Authorization', auth.ADMIN)).status).toBe(410);
    const detail = await api().get(`/api/v1/violations/${old.manifest.event_id}`).set('Authorization', auth.ADMIN);
    expect(detail.body.files.every((f: any) => f.url === null)).toBe(true);
    expect((await lastAudit('RETENTION_PURGE'))?.details).toMatchObject({ mode: 'purge_files', violations: expect.any(Number) });
    // A second run has nothing left to do.
    expect((await retention.run(new Date())).violations).toBe(0);
  });

  it('anonymize strips plate data; delete removes the rows (RETENTION_MODE)', async () => {
    const env = app.get<Env>(ENV);
    const retention = app.get(RetentionService);
    const saved = env.retentionMode;
    try {
      const a = samplePackage({ manifest: { occurred_at: '2026-01-02T10:00:00Z' } });
      await send(a);
      await api().patch(`/api/v1/violations/${a.manifest.event_id}/review`).set('Authorization', auth.ADMIN).send({ decision: 'CONFIRMED' });
      env.retentionMode = 'anonymize';
      await retention.run(new Date());
      const v = await prisma.violation.findUniqueOrThrow({ where: { id: a.manifest.event_id }, include: { ocrReads: true } });
      expect(v).toMatchObject({ plateText: null, confirmedPlate: null, plateConf: null });
      expect(v.ocrReads).toHaveLength(0);
      expect(v.details).toMatchObject({ anonymized_at: expect.any(String) });

      env.retentionMode = 'delete';
      await retention.run(new Date());
      expect(await prisma.violation.findUnique({ where: { id: a.manifest.event_id } })).toBeNull();
      expect(await prisma.evidenceFile.count({ where: { violationId: a.manifest.event_id } })).toBe(0);
    } finally {
      env.retentionMode = saved;
    }
  });
});

describe('login rate limit (decision 49)', () => {
  let limited: INestApplication;
  beforeAll(async () => {
    limited = await createTestApp({ LOGIN_RATE_LIMIT_MAX: '3', LOGIN_RATE_LIMIT_WINDOW_SECONDS: '60' });
  });
  afterAll(async () => {
    await limited?.close();
  });

  it('answers 429 with Retry-After after the configured attempts and audits it once per window', async () => {
    const login = () => request(limited.getHttpServer()).post('/api/v1/auth/login').send({ email: 'admin@f4.io', password: 'wrong-password' });
    const before = await prisma.auditLog.count({ where: { action: 'LOGIN_RATE_LIMITED' } });
    for (let i = 0; i < 3; i++) expect((await login()).status).toBe(401);
    const blocked = await login();
    expect(blocked.status).toBe(429);
    expect(Number(blocked.headers['retry-after'])).toBeGreaterThan(0);
    expect((await login()).status).toBe(429);
    // Even the right password is refused while blocked.
    const right = await request(limited.getHttpServer()).post('/api/v1/auth/login').send({ email: 'admin@f4.io', password: PASSWORD });
    expect(right.status).toBe(429);
    expect(await prisma.auditLog.count({ where: { action: 'LOGIN_RATE_LIMITED' } })).toBe(before + 1);
  });
});

describe('plate format per camera (decision 96)', () => {
  const plate = { status: 'READ', text: 'TS17C3932', consensus_conf: 1, reads: [] };

  it('ingest and officer review follow the country set on the camera', async () => {
    expect((await send(samplePackage({ manifest: { plate } }))).status).toBe(400); // CAM-01 is Turkish by default
    const cam = await api().post('/api/v1/cameras').set('Authorization', auth.ADMIN).send({ id: 'CAM-IN', name: 'IN', plateFormat: 'IN' });
    expect(cam.status).toBe(201);
    expect(cam.body.camera.plateFormat).toBe('IN');
    const pkg = samplePackage({ cameraId: 'CAM-IN', manifest: { plate } });
    expect((await send(pkg, cam.body.apiKey)).status).toBe(201);

    const url = `/api/v1/violations/${pkg.manifest.event_id}`;
    const review = (plateText: string) => api().patch(`${url}/review`).set('Authorization', auth.ADMIN).send({ decision: 'CONFIRMED', plateText });
    expect((await api().get(url).set('Authorization', auth.ADMIN)).body.camera.plateFormat).toBe('IN');
    expect((await review('34 ABC 123')).status).toBe(400);
    const ok = await review('ts 17 c 3932');
    expect(ok.body).toMatchObject({ confirmedPlate: 'TS17C3932', plateSource: 'OCR_ACCEPTED' });
    const found = await api().get('/api/v1/search/plates').query({ q: 'TS 17' }).set('Authorization', auth.ADMIN);
    expect(found.body.items.map((v: any) => v.id)).toEqual([pkg.manifest.event_id]);
  });

  it('is Turkish by default, can be changed and rejects unknown countries', async () => {
    const patch = (body: object) => api().patch('/api/v1/cameras/CAM-IN').set('Authorization', auth.ADMIN).send(body);
    const all = await api().get('/api/v1/cameras').set('Authorization', auth.ADMIN);
    expect(all.body.find((c: any) => c.id === 'CAM-01').plateFormat).toBe('TR');
    expect((await patch({ plateFormat: 'DE' })).status).toBe(400);
    expect((await patch({ plateFormat: 'TR' })).body.camera.plateFormat).toBe('TR');
  });
});
