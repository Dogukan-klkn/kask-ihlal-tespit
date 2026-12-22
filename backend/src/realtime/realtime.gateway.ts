import { Logger } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import {
  ConnectedSocket, MessageBody, OnGatewayConnection, SubscribeMessage, WebSocketGateway, WebSocketServer,
} from '@nestjs/websockets';
import type { Server, Socket } from 'socket.io';
import type { JwtPayload } from '../auth/jwt-auth.guard.js';
import { PrismaService } from '../prisma/prisma.service.js';

export const ROOM_ALL = 'all';
export const cameraRoom = (cameraId: string) => `camera:${cameraId}`;
const ROOM_RE = /^(all|camera:[A-Z][A-Z0-9]*(-[A-Z0-9]+)*)$/;

// Live events carry plates and violation summaries: only roles allowed to watch live / list
// violations may connect (PROJE.md 9.2). Auditors use the REST statistics instead.
const ALLOWED_ROLES = new Set(['ADMIN', 'OPERATOR']);

export interface ViolationSummary {
  id: string;
  cameraId: string;
  occurredAt: string;
  plateText: string | null; // OCR suggestion, shown as such until an officer confirms (decision 81)
  plateStatus: string;
  riderCount: number;
  violatorCount: number;
  reviewStatus: string;
  thumbnailUrl: string | null;
}

/** Socket.IO gateway (PROJE.md 9.4). Events only; images never travel over the socket (5.4). */
@WebSocketGateway()
export class RealtimeGateway implements OnGatewayConnection {
  @WebSocketServer() server!: Server;
  private readonly log = new Logger(RealtimeGateway.name);

  constructor(
    private readonly jwt: JwtService,
    private readonly prisma: PrismaService,
  ) {}

  async handleConnection(client: Socket): Promise<void> {
    const raw = client.handshake.auth?.token ?? client.handshake.headers.authorization?.replace(/^Bearer /, '');
    try {
      if (typeof raw !== 'string' || !raw) throw new Error('missing token');
      const payload = await this.jwt.verifyAsync<JwtPayload>(raw);
      const user = await this.prisma.user.findUnique({ where: { id: payload.sub }, select: { id: true, role: true, isActive: true } });
      if (!user?.isActive) throw new Error('user not found or inactive');
      if (!ALLOWED_ROLES.has(user.role)) throw new Error('role not allowed');
      client.data.userId = user.id;
      await client.join(ROOM_ALL);
    } catch (e) {
      client.emit('error', { message: 'unauthorized' });
      this.log.debug(`socket rejected: ${(e as Error).message}`);
      client.disconnect(true);
    }
  }

  /** Narrow the subscription: leave "all" and join e.g. "camera:CAM-01" (or back to "all"). */
  @SubscribeMessage('subscribe')
  async subscribe(@ConnectedSocket() client: Socket, @MessageBody() body: { rooms?: unknown }) {
    const rooms = Array.isArray(body?.rooms) ? body.rooms.filter((r): r is string => typeof r === 'string' && ROOM_RE.test(r)) : [];
    if (!rooms.length) return { ok: false, error: 'rooms must be ["all"] or ["camera:<ID>", ...]' };
    for (const r of client.rooms) if (r !== client.id) await client.leave(r);
    await client.join(rooms);
    return { ok: true, rooms };
  }

  emitViolationNew(summary: ViolationSummary): void {
    this.server?.to([ROOM_ALL, cameraRoom(summary.cameraId)]).emit('violation:new', summary);
  }

  emitViolationUpdated(cameraId: string, payload: Record<string, unknown>): void {
    this.server?.to([ROOM_ALL, cameraRoom(cameraId)]).emit('violation:updated', payload);
  }

  /** Demo state (decision 100) to every connected panel, whatever room it watches. */
  emitDemo(event: 'demo:status' | 'demo:reset', payload: object): void {
    this.server?.emit(event, payload);
  }

  emitCameraStatus(payload: { cameraId: string; status: string; fps: number | null; lastSeenAt: string | null }): void {
    this.server?.to([ROOM_ALL, cameraRoom(payload.cameraId)]).emit('camera:status', payload);
  }
}
