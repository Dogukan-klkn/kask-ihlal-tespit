import { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import request from 'supertest';
import { AppModule, configureApp } from '../src/app.module.js';
import { hashPassword } from '../src/auth/password.js';
import { readEnv } from '../src/config/env.js';
import { PrismaService } from '../src/prisma/prisma.service.js';
import { testDatabaseUrl } from './test-db.js';

const PASSWORD = 'test-password-1';
const ROLES = ['ADMIN', 'OPERATOR', 'AUDITOR'] as const;
type Role = (typeof ROLES)[number];

let app: INestApplication;
let prisma: PrismaService;
const token: Record<Role, string> = { ADMIN: '', OPERATOR: '', AUDITOR: '' };
const userId: Record<string, string> = {};
const api = () => request(app.getHttpServer());

async function login(email: string, password = PASSWORD) {
  return api().post('/api/v1/auth/login').send({ email, password });
}

async function auditActions(): Promise<string[]> {
  return (await prisma.auditLog.findMany({ orderBy: { id: 'asc' } })).map((a) => a.action);
}

beforeAll(async () => {
  process.env.DATABASE_URL = testDatabaseUrl();
  const moduleRef = await Test.createTestingModule({ imports: [AppModule] }).compile();
  app = configureApp(moduleRef.createNestApplication(), readEnv());
  await app.init();
  prisma = app.get(PrismaService);

  const passwordHash = await hashPassword(PASSWORD, 4);
  for (const role of ROLES) {
    const u = await prisma.user.create({ data: { email: `${role.toLowerCase()}@test.io`, fullName: role, role, passwordHash } });
    userId[role] = u.id;
  }
  const inactive = await prisma.user.create({
    data: { email: 'inactive@test.io', fullName: 'Inactive', role: 'ADMIN', passwordHash, isActive: false },
  });
  userId.INACTIVE = inactive.id;
  for (const role of ROLES) token[role] = (await login(`${role.toLowerCase()}@test.io`)).body.accessToken;
});

afterAll(async () => {
  await app?.close();
});

describe('auth', () => {
  it('login -> /auth/me returns the signed-in user, never the password hash', async () => {
    const res = await login('OPERATOR@Test.io '.trim()); // e-mail is case-insensitive
    expect(res.status).toBe(200);
    expect(res.body.accessToken).toEqual(expect.any(String));
    const me = await api().get('/api/v1/auth/me').set('Authorization', `Bearer ${res.body.accessToken}`);
    expect(me.status).toBe(200);
    expect(me.body).toEqual({ id: userId.OPERATOR, email: 'operator@test.io', fullName: 'OPERATOR', role: 'OPERATOR' });
    expect(JSON.stringify(me.body)).not.toMatch(/password/i);
  });

  it('wrong password, unknown e-mail and inactive user all give the same 401', async () => {
    const results = await Promise.all([login('admin@test.io', 'nope-nope'), login('ghost@test.io'), login('inactive@test.io')]);
    for (const r of results) {
      expect(r.status).toBe(401);
      expect(r.body.message).toBe('invalid e-mail or password');
    }
  });

  it('logins are written to the audit log (success and failure)', async () => {
    const before = await prisma.auditLog.count();
    await login('auditor@test.io');
    await login('auditor@test.io', 'wrong-password');
    const rows = await prisma.auditLog.findMany({ orderBy: { id: 'desc' }, take: 2 });
    expect(await prisma.auditLog.count()).toBe(before + 2);
    expect(rows[1]).toMatchObject({ action: 'LOGIN_SUCCESS', actorType: 'USER', userId: userId.AUDITOR });
    expect(rows[0]).toMatchObject({ action: 'LOGIN_FAILED', userId: userId.AUDITOR });
    expect(rows[0].details).toMatchObject({ email: 'auditor@test.io', reason: 'wrong_password' });
    expect(JSON.stringify(rows[0].details)).not.toContain('wrong-password');
  });

  it('no token -> 401, garbage token -> 401', async () => {
    expect((await api().get('/api/v1/auth/me')).status).toBe(401);
    expect((await api().get('/api/v1/auth/me').set('Authorization', 'Bearer x.y.z')).status).toBe(401);
    expect((await api().get('/api/v1/users')).status).toBe(401);
  });

  it('a deactivated user loses access immediately, even with a valid token', async () => {
    const passwordHash = await hashPassword(PASSWORD, 4);
    await prisma.user.create({ data: { email: 'temp@test.io', fullName: 'Temp', role: 'OPERATOR', passwordHash } });
    const t = (await login('temp@test.io')).body.accessToken;
    expect((await api().get('/api/v1/auth/me').set('Authorization', `Bearer ${t}`)).status).toBe(200);
    await prisma.user.update({ where: { email: 'temp@test.io' }, data: { isActive: false } });
    expect((await api().get('/api/v1/auth/me').set('Authorization', `Bearer ${t}`)).status).toBe(401);
  });

  it('rejects malformed login bodies with 400', async () => {
    expect((await api().post('/api/v1/auth/login').send({ email: 'not-an-email', password: 'x' })).status).toBe(400);
    expect((await api().post('/api/v1/auth/login').send({ email: 'a@b.io', password: 'x', extra: 1 })).status).toBe(400);
  });
});

describe('RBAC matrix (PROJE.md 9.2 / 9.3, F3 routes)', () => {
  // [method, path, body, roles allowed]
  const routes: Array<[string, string, object | undefined, Role[]]> = [
    ['get', '/api/v1/auth/me', undefined, ['ADMIN', 'OPERATOR', 'AUDITOR']],
    ['get', '/api/v1/users', undefined, ['ADMIN']],
    ['post', '/api/v1/users', { email: 'x@test.io' }, ['ADMIN']],
    ['patch', '/api/v1/users/00000000-0000-4000-8000-000000000000', {}, ['ADMIN']],
    ['get', '/api/v1/cameras', undefined, ['ADMIN']],
    ['post', '/api/v1/cameras', {}, ['ADMIN']],
    ['patch', '/api/v1/cameras/CAM-NONE', {}, ['ADMIN']],
    ['get', '/api/v1/audit-logs', undefined, ['ADMIN', 'AUDITOR']],
  ];

  for (const [method, path, body, allowed] of routes) {
    for (const role of ROLES) {
      const ok = allowed.includes(role);
      it(`${method.toUpperCase()} ${path} as ${role} -> ${ok ? 'allowed' : '403'}`, async () => {
        const req = (api() as unknown as Record<string, (p: string) => request.Test>)[method](path)
          .set('Authorization', `Bearer ${token[role]}`);
        const res = body ? await req.send(body) : await req;
        if (ok) expect(res.status).not.toBe(403); // allowed: 200, or 400/404 for the dummy bodies/ids
        else expect(res.status).toBe(403);
        expect(res.status).not.toBe(401);
      });
    }
  }
});

describe('users (Admin)', () => {
  it('creates, lists and updates users; hashes are never returned; changes are audited', async () => {
    const admin = `Bearer ${token.ADMIN}`;
    const created = await api().post('/api/v1/users').set('Authorization', admin)
      .send({ email: ' New.Op@Test.io ', password: 'long-enough-1', fullName: ' New Operator ', role: 'OPERATOR' });
    expect(created.status).toBe(201);
    expect(created.body).toMatchObject({ email: 'new.op@test.io', fullName: 'New Operator', role: 'OPERATOR', isActive: true });
    expect(created.body).not.toHaveProperty('passwordHash');

    expect((await api().post('/api/v1/users').set('Authorization', admin)
      .send({ email: 'new.op@test.io', password: 'long-enough-1', fullName: 'Dup', role: 'OPERATOR' })).status).toBe(409);
    expect((await api().post('/api/v1/users').set('Authorization', admin)
      .send({ email: 'short@test.io', password: 'short', fullName: 'S', role: 'OPERATOR' })).status).toBe(400);
    expect((await api().post('/api/v1/users').set('Authorization', admin)
      .send({ email: 'role@test.io', password: 'long-enough-1', fullName: 'R', role: 'ROOT' })).status).toBe(400);

    const list = await api().get('/api/v1/users?pageSize=100').set('Authorization', admin);
    expect(list.status).toBe(200);
    expect(list.body.items.map((u: { email: string }) => u.email)).toContain('new.op@test.io');
    expect(JSON.stringify(list.body)).not.toMatch(/passwordHash|\$2[aby]\$/);

    const upd = await api().patch(`/api/v1/users/${created.body.id}`).set('Authorization', admin)
      .send({ role: 'AUDITOR', password: 'another-pass-2' });
    expect(upd.status).toBe(200);
    expect(upd.body.role).toBe('AUDITOR');
    expect((await login('new.op@test.io', 'another-pass-2')).status).toBe(200);

    const actions = await auditActions();
    expect(actions).toContain('USER_CREATED');
    expect(actions).toContain('USER_UPDATED');
  });

  it('an Admin cannot deactivate or demote their own account', async () => {
    const admin = `Bearer ${token.ADMIN}`;
    expect((await api().patch(`/api/v1/users/${userId.ADMIN}`).set('Authorization', admin).send({ isActive: false })).status).toBe(400);
    expect((await api().patch(`/api/v1/users/${userId.ADMIN}`).set('Authorization', admin).send({ role: 'OPERATOR' })).status).toBe(400);
    expect((await api().patch('/api/v1/users/00000000-0000-4000-8000-000000000000').set('Authorization', admin).send({ fullName: 'x' })).status).toBe(404);
  });
});

describe('cameras (Admin) and API keys', () => {
  it('creates a camera, returns the key once and stores only its hash', async () => {
    const admin = `Bearer ${token.ADMIN}`;
    const res = await api().post('/api/v1/cameras').set('Authorization', admin)
      .send({ id: 'CAM-01', name: 'Ana Yol', location: 'Giriş', streamUrl: 'http://localhost:8001/stream/CAM-01.mjpg' });
    expect(res.status).toBe(201);
    expect(res.body.apiKey).toMatch(/^ck_/);
    expect(res.body.camera).toMatchObject({ id: 'CAM-01', status: 'OFFLINE' });
    expect(res.body.camera).not.toHaveProperty('apiKeyHash');

    const row = await prisma.camera.findUniqueOrThrow({ where: { id: 'CAM-01' } });
    expect(row.apiKeyHash).toMatch(/^[0-9a-f]{64}$/);
    expect(row.apiKeyHash).not.toContain(res.body.apiKey);

    const list = await api().get('/api/v1/cameras').set('Authorization', admin);
    expect(JSON.stringify(list.body)).not.toMatch(/apiKey/);
    expect((await api().post('/api/v1/cameras').set('Authorization', admin).send({ id: 'CAM-01', name: 'x' })).status).toBe(409);
    expect((await api().post('/api/v1/cameras').set('Authorization', admin).send({ id: 'cam 1', name: 'x' })).status).toBe(400);
  });

  it('rotating the key replaces the stored hash and is audited', async () => {
    const admin = `Bearer ${token.ADMIN}`;
    const before = (await prisma.camera.findUniqueOrThrow({ where: { id: 'CAM-01' } })).apiKeyHash;
    const res = await api().patch('/api/v1/cameras/CAM-01').set('Authorization', admin).send({ rotateKey: true, name: 'Ana Yol 2' });
    expect(res.status).toBe(200);
    expect(res.body.apiKey).toMatch(/^ck_/);
    expect(res.body.camera.name).toBe('Ana Yol 2');
    expect((await prisma.camera.findUniqueOrThrow({ where: { id: 'CAM-01' } })).apiKeyHash).not.toBe(before);
    const plain = await api().patch('/api/v1/cameras/CAM-01').set('Authorization', admin).send({ location: 'Kavşak' });
    expect(plain.body).not.toHaveProperty('apiKey');
    expect(await auditActions()).toEqual(expect.arrayContaining(['CAMERA_CREATED', 'CAMERA_UPDATED', 'CAMERA_KEY_ROTATED']));
  });
});

describe('audit log', () => {
  it('Admin and Auditor can page and filter it', async () => {
    const res = await api().get('/api/v1/audit-logs?action=LOGIN_FAILED&pageSize=5').set('Authorization', `Bearer ${token.AUDITOR}`);
    expect(res.status).toBe(200);
    expect(res.body.total).toBeGreaterThan(0);
    expect(res.body.items.every((i: { action: string }) => i.action === 'LOGIN_FAILED')).toBe(true);
    expect(res.body.items.length).toBeLessThanOrEqual(5);
    expect((await api().get('/api/v1/audit-logs?pageSize=1000').set('Authorization', `Bearer ${token.ADMIN}`)).status).toBe(400);
  });

  it('is append-only at database level', async () => {
    await expect(prisma.auditLog.updateMany({ data: { action: 'TAMPERED' } })).rejects.toThrow(/append-only/);
    await expect(prisma.auditLog.deleteMany({})).rejects.toThrow(/append-only/);
  });
});
