import { ExecutionContext, ForbiddenException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { IS_PUBLIC, ROLES } from './decorators.js';
import { RolesGuard } from './roles.guard.js';

type Meta = { roles?: string[]; isPublic?: boolean };

function ctx(user: { role: string } | undefined): ExecutionContext {
  return {
    getHandler: () => 'handler',
    getType: () => 'http',
    getClass: () => 'class',
    switchToHttp: () => ({ getRequest: () => ({ user }) }),
  } as unknown as ExecutionContext;
}

function guard(meta: Meta): RolesGuard {
  const reflector = { getAllAndOverride: (key: string) => (key === ROLES ? meta.roles : key === IS_PUBLIC ? meta.isPublic : undefined) };
  return new RolesGuard(reflector as unknown as Reflector);
}

const ROLES_ALL = ['ADMIN', 'OPERATOR', 'AUDITOR'] as const;

describe('RolesGuard', () => {
  // PROJE.md 9.2 role sets used by the API (F3 routes and the ones F4 will add).
  const matrix: Record<string, string[]> = {
    'users / cameras / review / delete': ['ADMIN'],
    'violations / evidence / search': ['ADMIN', 'OPERATOR'],
    'audit-logs / evidence verify': ['ADMIN', 'AUDITOR'],
  };

  for (const [route, allowed] of Object.entries(matrix)) {
    for (const role of ROLES_ALL) {
      it(`${route}: ${role} -> ${allowed.includes(role) ? 'allowed' : '403'}`, () => {
        const g = guard({ roles: allowed });
        if (allowed.includes(role)) expect(g.canActivate(ctx({ role }))).toBe(true);
        else expect(() => g.canActivate(ctx({ role }))).toThrow(ForbiddenException);
      });
    }
  }

  it('routes without @Roles allow every signed-in role (e.g. /auth/me, stats)', () => {
    for (const role of ROLES_ALL) expect(guard({}).canActivate(ctx({ role }))).toBe(true);
    expect(guard({ roles: [] }).canActivate(ctx({ role: 'AUDITOR' }))).toBe(true);
  });

  it('public routes skip the role check', () => {
    expect(guard({ isPublic: true, roles: ['ADMIN'] }).canActivate(ctx(undefined))).toBe(true);
  });

  it('a role-restricted route without a user is forbidden', () => {
    expect(() => guard({ roles: ['ADMIN'] }).canActivate(ctx(undefined))).toThrow(ForbiddenException);
  });
});
