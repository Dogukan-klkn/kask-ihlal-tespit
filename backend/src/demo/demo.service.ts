// "Canlı demoyu başlat" (decision 100). Only active with DEMO_MODE=true.
//
// start(): the previous runs' violations are soft deleted (deleted_by NULL = SYSTEM, reason
// "demo reset"), the demo control service restarts the videos and switches detection on, and the
// run stops by itself after DEMO_RUN_SECONDS. A violation belongs to a run when its camera is in
// the run and its occurred_at lies in [started_at, ended_at]; violations without a run (real or
// prepared demo data) are never touched. A package of an already reset run that arrives late is
// stored soft deleted at once and logged as DEMO_LATE_DISCARD. Nothing is ever hard deleted.
import { Inject, Injectable, Logger, OnModuleDestroy, OnModuleInit, ServiceUnavailableException } from '@nestjs/common';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthUser } from '../auth/decorators.js';
import { ENV, type Env } from '../config/env.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { RealtimeGateway } from '../realtime/realtime.gateway.js';
import { DemoControlClient, DemoControlError } from './demo-control.client.js';

export const DEMO_RESET_REASON = 'demo reset';
export const DEMO_LATE_REASON = 'demo reset (late package)';

export interface DemoStatus {
  running: boolean;
  runId: number | null;
  startedAt: string | null;
  endsAt: string | null;
  remainingSeconds: number;
  runSeconds: number;
  cameras: string[];
  lastRunId: number | null;
  lastEndedAt: string | null;
}

interface CurrentRun {
  id: number;
  startedAt: Date;
  plannedEnd: Date;
  cameras: string[];
  startedById: string;
}

export interface RunAssignment {
  demoRunId: number | null;
  discard: boolean; // the run was already reset: store soft deleted (late package)
}

@Injectable()
export class DemoService implements OnModuleInit, OnModuleDestroy {
  private readonly log = new Logger(DemoService.name);
  private current: CurrentRun | null = null;
  private last: { id: number; endedAt: Date } | null = null;
  private timer: NodeJS.Timeout | null = null;
  private chain: Promise<unknown> = Promise.resolve(); // start / stop run one at a time

  constructor(
    @Inject(ENV) private readonly env: Env,
    private readonly prisma: PrismaService,
    private readonly audit: AuditService,
    private readonly realtime: RealtimeGateway,
    private readonly control: DemoControlClient,
  ) {}

  get enabled(): boolean {
    return this.env.demo !== null;
  }

  /** A run left open by a stopped backend is closed: the system starts in "Durdu". */
  async onModuleInit(): Promise<void> {
    if (!this.enabled) return;
    await this.prisma.demoRun.updateMany({ where: { endedAt: null }, data: { endedAt: new Date(), endReason: 'BACKEND_RESTART' } });
    const last = await this.prisma.demoRun.findFirst({ orderBy: { id: 'desc' }, select: { id: true, endedAt: true } });
    if (last?.endedAt) this.last = { id: last.id, endedAt: last.endedAt };
  }

  onModuleDestroy(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  status(now = new Date()): DemoStatus {
    const c = this.current;
    return {
      running: c !== null,
      runId: c?.id ?? null,
      startedAt: c?.startedAt.toISOString() ?? null,
      endsAt: c?.plannedEnd.toISOString() ?? null,
      remainingSeconds: c ? Math.max(0, Math.ceil((c.plannedEnd.getTime() - now.getTime()) / 1000)) : 0,
      runSeconds: this.env.demo?.runSeconds ?? 0,
      cameras: c?.cameras ?? [],
      lastRunId: this.last?.id ?? null,
      lastEndedAt: this.last?.endedAt.toISOString() ?? null,
    };
  }

  /** Start, or restart while running. */
  start(user: AuthUser, ip: string | null): Promise<DemoStatus> {
    return this.serial(() => this.doStart(user, ip));
  }

  /** Called by the timer; exposed for tests. */
  autoStop(runId: number): Promise<void> {
    return this.serial(() => this.doAutoStop(runId));
  }

  /** Ingest: which run a new violation belongs to. */
  async assign(cameraId: string, occurredAt: Date): Promise<RunAssignment> {
    if (!this.enabled) return { demoRunId: null, discard: false };
    const run = await this.prisma.demoRun.findFirst({
      where: { cameras: { has: cameraId }, startedAt: { lte: occurredAt }, OR: [{ endedAt: null }, { endedAt: { gte: occurredAt } }] },
      orderBy: { id: 'desc' },
      select: { id: true, resetAt: true },
    });
    return run ? { demoRunId: run.id, discard: run.resetAt !== null } : { demoRunId: null, discard: false };
  }

  // ------------------------------------------------------------------ internals
  private serial<T>(fn: () => Promise<T>): Promise<T> {
    const next = this.chain.then(fn, fn);
    this.chain = next.catch(() => undefined);
    return next;
  }

  private async doStart(user: AuthUser, ip: string | null): Promise<DemoStatus> {
    const demo = this.env.demo!;
    const previous = this.current;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    const startedAt = new Date();
    if (previous) await this.endRun(previous.id, 'RESTART', startedAt);
    this.current = null;

    // The run exists before the videos start, so no violation of it can arrive untagged.
    const plannedEnd = new Date(startedAt.getTime() + demo.runSeconds * 1000);
    const run = await this.prisma.demoRun.create({ data: { startedAt, plannedEnd, startedById: user.id, cameras: [] } });
    let cameras: string[];
    try {
      ({ cameras } = await this.control.start());
    } catch (e) {
      await this.endRun(run.id, 'CONTROL_FAILED', new Date());
      this.emitStatus();
      const msg = e instanceof DemoControlError ? e.message : String(e);
      this.log.error(msg);
      throw new ServiceUnavailableException(msg);
    }
    await this.prisma.demoRun.update({ where: { id: run.id }, data: { cameras } });

    const reset = await this.resetPreviousRuns(run.id, user, ip);
    await this.audit.log({
      action: previous ? AuditAction.DEMO_RESTART : AuditAction.DEMO_START, actorType: 'USER', userId: user.id,
      entityType: 'demo_run', entityId: String(run.id), ip,
      details: { runId: run.id, previousRunId: previous?.id ?? null, cameras, runSeconds: demo.runSeconds, resetViolations: reset },
    });
    this.current = { id: run.id, startedAt, plannedEnd, cameras, startedById: user.id };
    this.timer = setTimeout(() => void this.autoStop(run.id).catch((e) => this.log.error(`auto stop failed: ${e}`)), demo.runSeconds * 1000);
    this.timer.unref?.();
    this.emitStatus();
    return this.status();
  }

  private async doAutoStop(runId: number): Promise<void> {
    const c = this.current;
    if (!c || c.id !== runId) return; // restarted in the meantime
    this.timer = null;
    let controlError: string | null = null;
    try {
      await this.control.stop();
    } catch (e) {
      controlError = (e as Error).message;
      this.log.error(`demo stop: ${controlError}`);
    }
    const endedAt = new Date();
    await this.endRun(runId, 'AUTO_STOP', endedAt);
    this.current = null;
    await this.audit.log({
      action: AuditAction.DEMO_AUTO_STOP, actorType: 'SYSTEM', entityType: 'demo_run', entityId: String(runId),
      details: { runId, startedBy: c.startedById, startedAt: c.startedAt.toISOString(), controlError },
    });
    this.emitStatus();
  }

  private async endRun(id: number, reason: string, endedAt: Date): Promise<void> {
    await this.prisma.demoRun.update({ where: { id }, data: { endedAt, endReason: reason } });
    this.last = { id, endedAt };
  }

  /** Soft delete every violation of every earlier run that is not reset yet. */
  private async resetPreviousRuns(newRunId: number, user: AuthUser, ip: string | null): Promise<number> {
    const runs = await this.prisma.demoRun.findMany({ where: { id: { not: newRunId }, resetAt: null }, select: { id: true, endReason: true } });
    const now = new Date();
    // A start that never reached the control service recorded nothing: closed without a log entry.
    const failed = runs.filter((r) => r.endReason === 'CONTROL_FAILED').map((r) => r.id);
    if (failed.length) await this.prisma.demoRun.updateMany({ where: { id: { in: failed } }, data: { resetAt: now } });
    const runIds = runs.filter((r) => r.endReason !== 'CONTROL_FAILED').map((r) => r.id);
    if (!runIds.length) return 0;
    const [deleted] = await this.prisma.$transaction([
      this.prisma.violation.updateMany({
        where: { demoRunId: { in: runIds }, deletedAt: null },
        data: { deletedAt: now, deletedById: null, deleteReason: DEMO_RESET_REASON },
      }),
      this.prisma.demoRun.updateMany({ where: { id: { in: runIds } }, data: { resetAt: now } }),
    ]);
    await this.audit.log({
      action: AuditAction.DEMO_RESET, actorType: 'USER', userId: user.id, entityType: 'demo_run', entityId: String(newRunId), ip,
      details: { deletedBy: 'SYSTEM', reason: DEMO_RESET_REASON, runIds, violations: deleted.count, newRunId },
    });
    this.realtime.emitDemo('demo:reset', { runIds, violations: deleted.count });
    return deleted.count;
  }

  private emitStatus(): void {
    this.realtime.emitDemo('demo:status', this.status());
  }
}
