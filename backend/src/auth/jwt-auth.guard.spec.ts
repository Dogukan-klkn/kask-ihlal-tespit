import { ExecutionContext, UnauthorizedException } from '@nestjs/common';
import { WsException } from '@nestjs/websockets';
import { Reflector } from '@nestjs/core';
import { JwtService } from '@nestjs/jwt';
import type { PrismaService } from '../prisma/prisma.service.js';
import { IS_PUBLIC } from './decorators.js';
import { JwtAuthGuard } from './jwt-auth.guard.js';

const jwt = new JwtService({ secret: 'unit-test-secret', signOptions: { expiresIn: '1h' } });
const ACTIVE = { id: 'u1', email: 'a@x.io', fullName: 'A', role: 'OPERATOR', isActive: true };

function setup(opts: { isPublic?: boolean; user?: typeof ACTIVE | null } = {}) {
  const reflector = { getAllAndOverride: (k: string) => (k === IS_PUBLIC ? opts.isPublic : undefined) } as unknown as Reflector;
  const findUnique = vi.fn().mockResolvedValue(opts.user === undefined ? ACTIVE : opts.user);
  const prisma = { user: { findUnique } } as unknown as PrismaService;
  return { guard: new JwtAuthGuard(reflector, jwt, prisma), findUnique };
}

function ctx(authorization?: string) {
  const req: Record<string, unknown> = { headers: authorization ? { authorization } : {} };
  const c = {
    getHandler: () => 'h',
    getClass: () => 'c',
    getType: () => 'http',
    switchToHttp: () => ({ getRequest: () => req }),
  } as unknown as ExecutionContext;
  return { c, req };
}

describe('JwtAuthGuard', () => {
  it('public routes need no token', async () => {
    const { guard } = setup({ isPublic: true });
    await expect(guard.canActivate(ctx().c)).resolves.toBe(true);
  });

  it('missing token -> 401', async () => {
    await expect(setup().guard.canActivate(ctx().c)).rejects.toThrow(UnauthorizedException);
    await expect(setup().guard.canActivate(ctx('Basic abc').c)).rejects.toThrow(UnauthorizedException);
  });

  it('invalid or foreign-signed token -> 401', async () => {
    const foreign = await new JwtService({ secret: 'other' }).signAsync({ sub: 'u1', role: 'ADMIN' });
    await expect(setup().guard.canActivate(ctx('Bearer not.a.jwt').c)).rejects.toThrow(UnauthorizedException);
    await expect(setup().guard.canActivate(ctx(`Bearer ${foreign}`).c)).rejects.toThrow(UnauthorizedException);
  });

  it('expired token -> 401', async () => {
    const expired = await jwt.signAsync({ sub: 'u1', role: 'ADMIN' }, { expiresIn: -10 });
    await expect(setup().guard.canActivate(ctx(`Bearer ${expired}`).c)).rejects.toThrow(UnauthorizedException);
  });

  it('valid token of an inactive or deleted user -> 401', async () => {
    const token = await jwt.signAsync({ sub: 'u1', role: 'ADMIN' });
    await expect(setup({ user: { ...ACTIVE, isActive: false } }).guard.canActivate(ctx(`Bearer ${token}`).c)).rejects.toThrow(UnauthorizedException);
    await expect(setup({ user: null }).guard.canActivate(ctx(`Bearer ${token}`).c)).rejects.toThrow(UnauthorizedException);
  });

  it('valid token attaches the current user with the role from the database', async () => {
    // The token still says ADMIN, but the database role (OPERATOR) is what counts.
    const token = await jwt.signAsync({ sub: 'u1', role: 'ADMIN' });
    const { guard, findUnique } = setup();
    const { c, req } = ctx(`Bearer ${token}`);
    await expect(guard.canActivate(c)).resolves.toBe(true);
    expect(findUnique).toHaveBeenCalledWith(expect.objectContaining({ where: { id: 'u1' } }));
    expect(req.user).toEqual({ id: 'u1', email: 'a@x.io', fullName: 'A', role: 'OPERATOR' });
  });

  it('socket messages pass only on a connection authenticated at the handshake', async () => {
    const ws = (data: object) =>
      ({ getHandler: () => 'h', getClass: () => 'c', getType: () => 'ws', switchToWs: () => ({ getClient: () => ({ data }) }) }) as unknown as ExecutionContext;
    await expect(setup().guard.canActivate(ws({ userId: 'u1' }))).resolves.toBe(true);
    await expect(setup().guard.canActivate(ws({}))).rejects.toThrow(WsException);
  });
});
