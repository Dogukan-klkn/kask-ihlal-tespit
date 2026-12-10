import { Inject, Injectable, Logger, OnApplicationBootstrap, OnModuleDestroy } from '@nestjs/common';
import { ENV, type Env } from '../config/env.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { RealtimeGateway } from '../realtime/realtime.gateway.js';

/** Marks cameras OFFLINE when no heartbeat arrived for CAMERA_OFFLINE_AFTER_SECONDS (FR-34). */
@Injectable()
export class CameraStatusService implements OnApplicationBootstrap, OnModuleDestroy {
  private readonly log = new Logger(CameraStatusService.name);
  private timer?: NodeJS.Timeout;

  constructor(
    @Inject(ENV) private readonly env: Env,
    private readonly prisma: PrismaService,
    private readonly realtime: RealtimeGateway,
  ) {}

  onApplicationBootstrap(): void {
    if (process.env.NODE_ENV === 'test') return; // tests call sweep() directly
    this.timer = setInterval(
      () => void this.sweep().catch((e) => this.log.error(`camera status sweep failed: ${e}`)),
      this.env.cameraOfflineAfterSeconds * 1000,
    );
    this.timer.unref();
  }

  onModuleDestroy(): void {
    if (this.timer) clearInterval(this.timer);
  }

  async sweep(now = new Date()): Promise<string[]> {
    const limit = new Date(now.getTime() - this.env.cameraOfflineAfterSeconds * 1000);
    const stale = await this.prisma.camera.findMany({
      where: { status: 'ONLINE', OR: [{ lastSeenAt: null }, { lastSeenAt: { lt: limit } }] },
      select: { id: true, lastSeenAt: true },
    });
    if (!stale.length) return [];
    await this.prisma.camera.updateMany({ where: { id: { in: stale.map((c) => c.id) } }, data: { status: 'OFFLINE' } });
    for (const c of stale) {
      this.realtime.emitCameraStatus({ cameraId: c.id, status: 'OFFLINE', fps: null, lastSeenAt: c.lastSeenAt?.toISOString() ?? null });
    }
    return stale.map((c) => c.id);
  }
}
