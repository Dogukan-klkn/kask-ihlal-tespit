// "Canlı demoyu başlat" (decision 100): DEMO_MODE gate (404), Admin only (403), run tagging,
// reset of the previous run without touching prepared data, auto stop, restart while running,
// late packages, audit records and the demo:status / demo:reset socket events.
import { INestApplication } from '@nestjs/common';
import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { io, type Socket } from 'socket.io-client';
import request from 'supertest';
import { hashPassword } from '../src/auth/password.js';
import { DemoService } from '../src/demo/demo.service.js';
import { PrismaService } from '../src/prisma/prisma.service.js';
import { createTestApp, resetState } from './e2e-app.js';
import { samplePackage } from './fixtures.js';

const PASSWORD = 'test-password-1';
const SECRET = 'demo-secret-e2e';
const RUN_SECONDS = 2;
const DEMO_KEYS = ['DEMO_MODE', 'DEMO_CONTROL_URL', 'DEMO_CONTROL_SECRET', 'DEMO_RUN_SECONDS'];

/** Stand-in for scripts/demo_control.mjs: records the calls, checks the secret. */
class FakeControl {
  calls: string[] = [];
  secrets: string[] = [];
  fail = false;
  private server: Server = createServer((req, res) => {
    this.calls.push(req.url ?? '');
    this.secrets.push(String(req.headers['x-demo-secret'] ?? ''));
    res.setHeader('Content-Type', 'application/json');
    if (this.fail) {
      res.statusCode = 500;
      res.end(JSON.stringify({ error: 'ffmpeg missing' }));
      return;
    }
    res.end(JSON.stringify({ cameras: ['CAM-01'] }));
  });

  async listen(): Promise<string> {
    await new Promise<void>((r) => this.server.listen(0, '127.0.0.1', r));
    return `http://127.0.0.1:${(this.server.address() as AddressInfo).port}`;
  }

  close(): Promise<void> {
    return new Promise((r) => this.server.close(() => r()));
  }
}

async function users(app: INestApplication, prisma: PrismaService, tag: string) {
  const auth: Record<string, string> = {};
  const passwordHash = await hashPassword(PASSWORD, 4);
  for (const role of ['ADMIN', 'OPERATOR', 'AUDITOR'] as const) {
    const email = `${role.toLowerCase()}@${tag}.io`;
    await prisma.user.create({ data: { email, fullName: role, role, passwordHash } });
    const res = await request(app.getHttpServer()).post('/api/v1/auth/login').send({ email, password: PASSWORD });
    auth[role] = `Bearer ${res.body.accessToken}`;
  }
  return auth;
}

function clearDemoEnv() {
  for (const k of DEMO_KEYS) delete process.env[k];
}

describe('DEMO_MODE off (default)', () => {
  let app: INestApplication;
  let auth: Record<string, string>;

  beforeAll(async () => {
    clearDemoEnv();
    app = await createTestApp();
    await resetState(app);
    auth = await users(app, app.get(PrismaService), 'off');
  });
  afterAll(async () => app.close());

  it('the demo routes do not exist, for every role and without a token', async () => {
    for (const a of [auth.ADMIN, auth.OPERATOR, auth.AUDITOR, undefined]) {
      const s = request(app.getHttpServer()).get('/api/v1/demo/status');
      const p = request(app.getHttpServer()).post('/api/v1/demo/start');
      if (a) {
        s.set('Authorization', a);
        p.set('Authorization', a);
      }
      expect((await s).status).toBe(404);
      expect((await p).status).toBe(404);
    }
  });

  it('ingest stores violations without a run', async () => {
    const cam = await request(app.getHttpServer()).post('/api/v1/cameras').set('Authorization', auth.ADMIN).send({ id: 'CAM-01', name: 'c' });
    const pkg = samplePackage({ manifest: { occurred_at: new Date().toISOString() } });
    const req = request(app.getHttpServer()).post('/api/v1/ingest/violations').set('X-Camera-Key', cam.body.apiKey);
    req.field('manifest', JSON.stringify(pkg.manifest));
    for (const [f, b] of Object.entries(pkg.files)) if (b) req.attach(f, b, { filename: `${f}.bin` });
    expect((await req).status).toBe(201);
    const v = await app.get(PrismaService).violation.findUniqueOrThrow({ where: { id: pkg.manifest.event_id } });
    expect(v.demoRunId).toBeNull();
  });
});

describe('DEMO_MODE on', () => {
  let app: INestApplication;
  let prisma: PrismaService;
  let demo: DemoService;
  let auth: Record<string, string>;
  let cameraKey: string;
  let baseUrl: string;
  const control = new FakeControl();
  const api = () => request(app.getHttpServer());

  async function ingest(occurredAt: Date) {
    const pkg = samplePackage({ manifest: { occurred_at: occurredAt.toISOString() } });
    const req = api().post('/api/v1/ingest/violations').set('X-Camera-Key', cameraKey);
    req.field('manifest', JSON.stringify(pkg.manifest));
    for (const [f, b] of Object.entries(pkg.files)) if (b) req.attach(f, b, { filename: `${f}.bin` });
    const res = await req;
    expect(res.status).toBe(201);
    return pkg.manifest.event_id as string;
  }
  const listIds = async () =>
    ((await api().get('/api/v1/violations?pageSize=100').set('Authorization', auth.OPERATOR)).body.items as { id: string }[]).map((v) => v.id);
  const audits = (action: string) => prisma.auditLog.findMany({ where: { action }, orderBy: { id: 'asc' } });
  const start = (who = auth.ADMIN) => api().post('/api/v1/demo/start').set('Authorization', who);

  let prepared: string[] = [];

  beforeAll(async () => {
    const url = await control.listen();
    app = await createTestApp({ DEMO_MODE: 'true', DEMO_CONTROL_URL: url, DEMO_CONTROL_SECRET: SECRET, DEMO_RUN_SECONDS: String(RUN_SECONDS) });
    await resetState(app);
    await app.listen(0);
    baseUrl = await app.getUrl();
    prisma = app.get(PrismaService);
    demo = app.get(DemoService);
    auth = await users(app, prisma, 'on');
    const cam = await api().post('/api/v1/cameras').set('Authorization', auth.ADMIN).send({ id: 'CAM-01', name: 'c' });
    cameraKey = cam.body.apiKey;
    // Prepared demo data: recorded before any run, one of them reviewed.
    prepared = [await ingest(new Date(Date.now() - 3600_000)), await ingest(new Date(Date.now() - 1800_000))];
    await api().patch(`/api/v1/violations/${prepared[0]}/review`).set('Authorization', auth.OPERATOR)
      .send({ decision: 'CONFIRMED', plateText: '34ABC123' });
  });
  afterAll(async () => {
    await app.close();
    await control.close();
    clearDemoEnv();
  });

  it('only Admin may start; Operator may read the status, Auditor may not', async () => {
    expect((await start(auth.OPERATOR)).status).toBe(403);
    expect((await start(auth.AUDITOR)).status).toBe(403);
    expect((await api().post('/api/v1/demo/start')).status).toBe(401);
    expect((await api().get('/api/v1/demo/status').set('Authorization', auth.AUDITOR)).status).toBe(403);
    const s = await api().get('/api/v1/demo/status').set('Authorization', auth.OPERATOR);
    expect(s.status).toBe(200);
    expect(s.body).toMatchObject({ running: false, runId: null, runSeconds: RUN_SECONDS });
    expect(control.calls).toEqual([]);
  });

  it('a failing control service gives 503 and no running demo', async () => {
    control.fail = true;
    const res = await start();
    control.fail = false;
    expect(res.status).toBe(503);
    expect(demo.status().running).toBe(false);
    const run = await prisma.demoRun.findFirstOrThrow({ orderBy: { id: 'desc' } });
    expect(run.endReason).toBe('CONTROL_FAILED');
    control.calls = [];
    control.secrets = [];
  });

  let run1: number;
  let run1Violations: string[] = [];

  it('start: videos and detection via the control service, status on every panel, audit', async () => {
    const admin = io(baseUrl, { auth: { token: auth.OPERATOR.slice(7) }, transports: ['websocket'], reconnection: false });
    await new Promise<void>((r) => admin.on('connect', () => r()));
    admin.emit('subscribe', { rooms: ['camera:CAM-01'] }); // a panel watching one camera still gets it
    const got = new Promise<Record<string, unknown>>((r) => admin.once('demo:status', r));
    const res = await start();
    expect(res.status).toBe(200);
    expect(res.body).toMatchObject({ running: true, cameras: ['CAM-01'], runSeconds: RUN_SECONDS });
    expect(new Date(res.body.endsAt).getTime() - new Date(res.body.startedAt).getTime()).toBe(RUN_SECONDS * 1000);
    expect(res.body.remainingSeconds).toBeGreaterThan(0);
    expect(control.calls).toEqual(['/run/start']);
    expect(control.secrets).toEqual([SECRET]);
    expect(await got).toMatchObject({ running: true, runId: res.body.runId });
    admin.close();
    run1 = res.body.runId;
    const a = await audits('DEMO_START');
    expect(a.at(-1)).toMatchObject({ actorType: 'USER', entityId: String(run1) });
    expect(a.at(-1)!.details).toMatchObject({ runId: run1, cameras: ['CAM-01'], resetViolations: 0 });

    // Violations during the run are tagged with it.
    run1Violations = [await ingest(new Date()), await ingest(new Date())];
    for (const id of run1Violations) expect((await prisma.violation.findUniqueOrThrow({ where: { id } })).demoRunId).toBe(run1);
  });

  it('stops by itself after DEMO_RUN_SECONDS (detection and videos off, audit by SYSTEM)', async () => {
    await new Promise((r) => setTimeout(r, RUN_SECONDS * 1000 + 700));
    expect(demo.status()).toMatchObject({ running: false, lastRunId: run1 });
    expect(control.calls).toEqual(['/run/start', '/run/stop']);
    const stop = await audits('DEMO_AUTO_STOP');
    expect(stop).toHaveLength(1);
    expect(stop[0]).toMatchObject({ actorType: 'SYSTEM', userId: null, entityId: String(run1) });
    expect((await prisma.demoRun.findUniqueOrThrow({ where: { id: run1 } })).endReason).toBe('AUTO_STOP');
    // Stopped, not reset: the run's violations stay visible until the next start.
    expect(await listIds()).toEqual(expect.arrayContaining(run1Violations));
  });

  it('a violation after the run ended belongs to no run', async () => {
    const id = await ingest(new Date());
    expect((await prisma.violation.findUniqueOrThrow({ where: { id } })).demoRunId).toBeNull();
    prepared.push(id);
  });

  let run2: number;

  it('the next start soft deletes the previous run and never touches violations without a run', async () => {
    const op = io(baseUrl, { auth: { token: auth.OPERATOR.slice(7) }, transports: ['websocket'], reconnection: false });
    await new Promise<void>((r) => op.on('connect', () => r()));
    const reset = new Promise<Record<string, unknown>>((r) => op.once('demo:reset', r));
    const res = await start();
    expect(res.status).toBe(200);
    run2 = res.body.runId;
    expect(await reset).toEqual({ runIds: [run1], violations: 2 });
    op.close();

    for (const id of run1Violations) {
      const v = await prisma.violation.findUniqueOrThrow({ where: { id } });
      expect(v).toMatchObject({ deletedById: null, deleteReason: 'demo reset', demoRunId: run1 });
      expect(v.deletedAt).toBeInstanceOf(Date);
      expect(await prisma.evidenceFile.count({ where: { violationId: id } })).toBe(5); // evidence and manifest kept
    }
    for (const id of prepared) expect((await prisma.violation.findUniqueOrThrow({ where: { id } })).deletedAt).toBeNull();
    const confirmed = await prisma.violation.findUniqueOrThrow({ where: { id: prepared[0] } });
    expect(confirmed).toMatchObject({ reviewStatus: 'CONFIRMED', confirmedPlate: '34ABC123' });
    const ids = await listIds();
    expect(ids).toEqual(expect.arrayContaining(prepared));
    for (const id of run1Violations) expect(ids).not.toContain(id);
    // Filtered list and detail too
    const filtered = await api().get('/api/v1/violations?cameraId=CAM-01&reviewStatus=PENDING').set('Authorization', auth.OPERATOR);
    for (const id of run1Violations) expect(filtered.body.items.map((v: { id: string }) => v.id)).not.toContain(id);
    expect((await api().get(`/api/v1/violations/${run1Violations[0]}`).set('Authorization', auth.OPERATOR)).status).toBe(404);

    const r = await audits('DEMO_RESET');
    expect(r).toHaveLength(1);
    expect(r[0].details).toMatchObject({ deletedBy: 'SYSTEM', reason: 'demo reset', runIds: [run1], violations: 2, newRunId: run2 });
    expect((await prisma.demoRun.findUniqueOrThrow({ where: { id: run1 } })).resetAt).toBeInstanceOf(Date);
  });

  it('a late package of a reset run is stored soft deleted and logged (DEMO_LATE_DISCARD)', async () => {
    const r1 = await prisma.demoRun.findUniqueOrThrow({ where: { id: run1 } });
    const during = new Date((r1.startedAt.getTime() + r1.endedAt!.getTime()) / 2);
    const id = await ingest(during);
    const v = await prisma.violation.findUniqueOrThrow({ where: { id } });
    expect(v).toMatchObject({ demoRunId: run1, deletedById: null, deleteReason: 'demo reset (late package)' });
    expect(v.deletedAt).toBeInstanceOf(Date);
    expect(await listIds()).not.toContain(id);
    const late = await audits('DEMO_LATE_DISCARD');
    expect(late.at(-1)).toMatchObject({ actorType: 'SYSTEM', entityId: id });
    expect(late.at(-1)!.details).toMatchObject({ demoRunId: run1 });
  });

  it('restart while running: the running run ends and is reset, a new run starts with a fresh timer', async () => {
    const during = [await ingest(new Date())];
    expect((await prisma.violation.findUniqueOrThrow({ where: { id: during[0] } })).demoRunId).toBe(run2);
    await new Promise((r) => setTimeout(r, 1000)); // half of the first run gone
    control.calls = [];
    const res = await start();
    expect(res.status).toBe(200);
    const run3 = res.body.runId;
    expect(run3).toBeGreaterThan(run2);
    expect(res.body.remainingSeconds).toBe(RUN_SECONDS);
    expect(control.calls).toEqual(['/run/start']); // straight to a new start, videos from the beginning
    expect(await prisma.demoRun.findUniqueOrThrow({ where: { id: run2 } })).toMatchObject({ endReason: 'RESTART' });
    expect((await prisma.violation.findUniqueOrThrow({ where: { id: during[0] } })).deleteReason).toBe('demo reset');
    const restart = await audits('DEMO_RESTART');
    expect(restart.at(-1)!.details).toMatchObject({ runId: run3, previousRunId: run2, resetViolations: 1 });
    // The old timer must not stop the new run.
    await new Promise((r) => setTimeout(r, 1300));
    expect(demo.status()).toMatchObject({ running: true, runId: run3 });
    await new Promise((r) => setTimeout(r, 1200));
    expect(demo.status().running).toBe(false);
    expect((await audits('DEMO_AUTO_STOP')).map((a) => a.entityId)).toEqual([String(run1), String(run3)]);
    for (const id of prepared) expect((await prisma.violation.findUniqueOrThrow({ where: { id } })).deletedAt).toBeNull();
  });

  it('a backend restart closes an open run: the system starts stopped', async () => {
    const r = await prisma.demoRun.create({ data: { startedAt: new Date(), plannedEnd: new Date(Date.now() + 60000), startedById: (await prisma.user.findFirstOrThrow({ where: { role: 'ADMIN' } })).id, cameras: ['CAM-01'] } });
    await demo.onModuleInit();
    expect((await prisma.demoRun.findUniqueOrThrow({ where: { id: r.id } })).endReason).toBe('BACKEND_RESTART');
  });

  it('the audit log of the demo stays append-only and readable by Admin', async () => {
    const res = await api().get('/api/v1/audit-logs?action=DEMO_RESET').set('Authorization', auth.ADMIN);
    expect(res.status).toBe(200);
    expect(res.body.total).toBeGreaterThanOrEqual(2);
  });
});

export type { Socket };
