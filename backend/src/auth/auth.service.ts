import { Injectable, UnauthorizedException } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import { PrismaService } from '../prisma/prisma.service.js';
import type { AuthUser } from './decorators.js';
import type { JwtPayload } from './jwt-auth.guard.js';
import { DUMMY_HASH, verifyPassword } from './password.js';

export interface LoginResult {
  accessToken: string;
  user: AuthUser;
}

@Injectable()
export class AuthService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly jwt: JwtService,
    private readonly audit: AuditService,
  ) {}

  async login(emailInput: string, password: string, ip: string | null): Promise<LoginResult> {
    const email = emailInput.trim().toLowerCase();
    const user = await this.prisma.user.findUnique({ where: { email } });
    // Always run bcrypt so unknown e-mails and wrong passwords take the same time.
    const ok = await verifyPassword(password, user?.passwordHash ?? DUMMY_HASH);
    if (!user || !ok || !user.isActive) {
      const reason = !user ? 'unknown_email' : !ok ? 'wrong_password' : 'inactive_user';
      await this.audit.log({
        action: AuditAction.LOGIN_FAILED, actorType: 'USER', userId: user?.id ?? null,
        entityType: 'user', entityId: user?.id, ip, details: { email, reason },
      });
      // One message for every case: the response must not reveal which e-mails exist.
      throw new UnauthorizedException('invalid e-mail or password');
    }
    await this.audit.log({
      action: AuditAction.LOGIN_SUCCESS, actorType: 'USER', userId: user.id,
      entityType: 'user', entityId: user.id, ip,
    });
    const payload: JwtPayload = { sub: user.id, role: user.role };
    return {
      accessToken: await this.jwt.signAsync(payload),
      user: { id: user.id, email: user.email, fullName: user.fullName, role: user.role },
    };
  }
}
