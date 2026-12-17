import { Inject, Injectable, Logger, OnApplicationBootstrap } from '@nestjs/common';
import { SchedulerRegistry } from '@nestjs/schedule';
import { CronJob } from 'cron';
import { posix } from 'node:path';
import { Prisma } from '../generated/prisma/client.js';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import { ENV, type Env, type RetentionMode } from '../config/env.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { EvidenceStorage } from '../storage/storage.js';

export interface RetentionReport {
  mode: RetentionMode;
  cutoff: string;
  violations: number;
  filesPurged: number;
  errors: number;
}

// Rows handled per database round trip; a performance knob, not a policy value.
const BATCH = 100;

/**
 * Nightly retention (PROJE.md 9.6, FR-25): violations older than RETENTION_DAYS lose their
 * evidence files; metadata is kept (purge_files), stripped of plate data (anonymize) or removed
 * (delete) according to RETENTION_MODE. Each run is written to the audit log.
 */
@Injectable()
export class RetentionService implements OnApplicationBootstrap {
  private readonly log = new Logger(RetentionService.name);

  constructor(
    @Inject(ENV) private readonly env: Env,
    private readonly prisma: PrismaService,
    private readonly storage: EvidenceStorage,
    private readonly audit: AuditService,
    private readonly scheduler: SchedulerRegistry,
  ) {}

  onApplicationBootstrap(): void {
    if (process.env.NODE_ENV === 'test') return; // tests call run() directly
    // RETENTION_CRON comes from .env, so the job is registered at runtime (ScheduleModule stops it on shutdown).
    const job = CronJob.from({
      cronTime: this.env.retentionCron,
      onTick: () => void this.run().catch((e) => this.log.error(`retention run failed: ${e}`)),
    });
    this.scheduler.addCronJob('retention', job);
    job.start();
  }

  private candidates(mode: RetentionMode, cutoff: Date): Prisma.ViolationWhereInput {
    const old = { occurredAt: { lt: cutoff } };
    const unpurged = { files: { some: { purgedAt: null } } };
    if (mode === 'purge_files') return { ...old, ...unpurged };
    if (mode === 'anonymize') return { ...old, OR: [unpurged, { plateText: { not: null } }, { confirmedPlate: { not: null } }, { ocrReads: { some: {} } }] };
    return old; // delete
  }

  async run(now = new Date()): Promise<RetentionReport> {
    const mode = this.env.retentionMode;
    const cutoff = new Date(now.getTime() - this.env.retentionDays * 86_400_000);
    const report: RetentionReport = { mode, cutoff: cutoff.toISOString(), violations: 0, filesPurged: 0, errors: 0 };
    const failed = new Set<string>();

    for (;;) {
      const batch = await this.prisma.violation.findMany({
        where: { ...this.candidates(mode, cutoff), id: { notIn: [...failed] } },
        select: { id: true, files: { select: { id: true, storagePath: true, purgedAt: true } } },
        take: BATCH,
      });
      if (!batch.length) break;
      for (const v of batch) {
        try {
          report.filesPurged += await this.purgeFiles(v.files);
          await this.applyMode(mode, v.id, now);
          report.violations += 1;
        } catch (e) {
          failed.add(v.id);
          report.errors += 1;
          this.log.error(`retention failed for violation ${v.id}: ${String(e)}`);
        }
      }
    }
    await this.audit.log({
      action: AuditAction.RETENTION_PURGE, actorType: 'SYSTEM', entityType: 'violation',
      details: { ...report, retentionDays: this.env.retentionDays },
    });
    return report;
  }

  private async purgeFiles(files: { id: string; storagePath: string; purgedAt: Date | null }[]): Promise<number> {
    const live = files.filter((f) => !f.purgedAt);
    for (const f of live) await this.storage.remove(f.storagePath);
    // The upload folder only held this violation's files; remove it as well.
    const dirs = new Set(live.map((f) => posix.dirname(f.storagePath)));
    for (const d of dirs) await this.storage.removePrefix(d);
    if (live.length) {
      await this.prisma.evidenceFile.updateMany({ where: { id: { in: live.map((f) => f.id) } }, data: { purgedAt: new Date() } });
    }
    return live.length;
  }

  private async applyMode(mode: RetentionMode, id: string, now: Date): Promise<void> {
    if (mode === 'purge_files') return;
    if (mode === 'anonymize') {
      const v = await this.prisma.violation.findUniqueOrThrow({ where: { id }, select: { details: true } });
      const { plate_corrected: _, ...details } = (v.details ?? {}) as Prisma.JsonObject;
      await this.prisma.$transaction([
        this.prisma.ocrRead.deleteMany({ where: { violationId: id } }),
        this.prisma.violation.update({
          where: { id },
          data: { plateText: null, confirmedPlate: null, plateConf: null, reviewNote: null, details: { ...details, anonymized_at: now.toISOString() } as Prisma.InputJsonObject },
        }),
      ]);
      return;
    }
    await this.prisma.$transaction([
      this.prisma.violationRider.deleteMany({ where: { violationId: id } }),
      this.prisma.ocrRead.deleteMany({ where: { violationId: id } }),
      this.prisma.evidenceFile.deleteMany({ where: { violationId: id } }),
      this.prisma.violation.delete({ where: { id } }),
    ]);
  }
}
