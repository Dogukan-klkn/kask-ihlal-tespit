import { WsException } from '@nestjs/websockets';
import { CanActivate, ExecutionContext, Injectable, UnauthorizedException } from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { JwtService } from '@nestjs/jwt';
import { PrismaService } from '../prisma/prisma.service.js';
import { IS_PUBLIC, type AuthUser } from './decorators.js';

export interface JwtPayload {
  sub: string;
  role: string;
}

/**
 * Global guard: every route needs a valid bearer token unless marked @Public().
 * The user is re-read on each request so deactivation and role changes apply immediately.
 */
@Injectable()
export class JwtAuthGuard implements CanActivate {
  constructor(
    private readonly reflector: Reflector,
    private readonly jwt: JwtService,
    private readonly prisma: PrismaService,
  ) {}

  async canActivate(ctx: ExecutionContext): Promise<boolean> {
    const isPublic = this.reflector.getAllAndOverride<boolean>(IS_PUBLIC, [ctx.getHandler(), ctx.getClass()]);
    if (isPublic) return true;

    // Socket.IO messages: the gateway authenticates the handshake (JWT + role) and stores the
    // user id; a socket without it (rejected, or handshake not finished) may not send messages.
    if (ctx.getType() === 'ws') {
      if (!ctx.switchToWs().getClient<{ data?: { userId?: string } }>().data?.userId) throw new WsException('unauthorized');
      return true;
    }

    const req = ctx.switchToHttp().getRequest();
    const header: string | undefined = req.headers?.authorization;
    const token = header?.startsWith('Bearer ') ? header.slice(7).trim() : undefined;
    if (!token) throw new UnauthorizedException('missing bearer token');

    let payload: JwtPayload;
    try {
      payload = await this.jwt.verifyAsync<JwtPayload>(token);
    } catch {
      throw new UnauthorizedException('invalid or expired token');
    }
    const user = await this.prisma.user.findUnique({
      where: { id: payload.sub },
      select: { id: true, email: true, fullName: true, role: true, isActive: true },
    });
    if (!user || !user.isActive) throw new UnauthorizedException('user not found or inactive');
    const { isActive: _, ...authUser } = user;
    req.user = authUser satisfies AuthUser;
    return true;
  }
}
