import { BadRequestException, ConflictException, ForbiddenException, Inject, Injectable, Logger } from '@nestjs/common';
import { randomUUID } from 'node:crypto';
import { Prisma } from '../generated/prisma/client.js';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthCamera } from '../cameras/camera-key.guard.js';
import { ENV, type Env } from '../config/env.js';
import { DEMO_LATE_REASON, DemoService } from '../demo/demo.service.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { RealtimeGateway } from '../realtime/realtime.gateway.js';
import { EvidenceStorage } from '../storage/storage.js';
import { checkEvidence, EvidenceRejected, sha256, storagePrefix } from './evidence-files.js';
import { ManifestError, parseManifest, type Manifest } from './manifest.js';

export type IngestResult = { id: string; status: 'created' | 'duplicate' };

export interface HeartbeatInput {
  fps?: number;
  counts?: { bucket_start: Date; motorcycle_count: number; bicycle_count: number }[];
}

@Injectable()
export class IngestService {
  private readonly log = new Logger(IngestService.name);

  constructor(
    @Inject(ENV) private readonly env: Env,
    private readonly prisma: PrismaService,
    private readonly storage: EvidenceStorage,
    private readonly audit: AuditService,
    private readonly realtime: RealtimeGateway,
    private readonly demo: DemoService,
  ) {}

  async ingest(camera: AuthCamera, manifestText: string | undefined, uploads: Record<string, Buffer[] | undefined>, ip: string | null): Promise<IngestResult> {
    const reject = async (status: 'bad' | 'forbidden', message: string, reason: string, eventId?: string): Promise<never> => {
      await this.audit.log({
        action: AuditAction.VIOLATION_INGEST_REJECTED, actorType: 'CAMERA', entityType: 'camera', entityId: camera.id, ip,
        details: { reason, message: message.slice(0, 300), ...(eventId ? { eventId } : {}) },
      });
      throw status === 'forbidden' ? new ForbiddenException(message) : new BadRequestException(message);
    };

    // 1. Manifest: size, JSON, schema, camera identity.
    if (!manifestText) return reject('bad', 'missing "manifest" field', 'missing_manifest');
    const manifestBytes = Buffer.from(manifestText, 'utf8');
    if (manifestBytes.length > this.env.ingestMaxManifestBytes) return reject('bad', 'manifest too large', 'manifest_too_large');
    let manifest: Manifest;
    try {
      manifest = parseManifest(JSON.parse(manifestText), camera.plateFormat);
    } catch (e) {
      if (e instanceof SyntaxError || e instanceof ManifestError) return reject('bad', `invalid manifest: ${e.message}`, 'invalid_manifest');
      throw e;
    }
    if (manifest.camera_id !== camera.id) {
      return reject('forbidden', `manifest camera_id ${manifest.camera_id} does not match the API key's camera`, 'camera_mismatch', manifest.event_id);
    }

    // 2. Files: presence, size, type by signature, SHA-256 (FR-17, decision 48).
    let files;
    try {
      files = checkEvidence(uploads, manifest.files, this.env);
    } catch (e) {
      if (e instanceof EvidenceRejected) return reject('bad', e.message, e.reason, manifest.event_id);
      throw e;
    }

    // 3. Idempotency (FR-19): a valid resend of a known event_id never creates a second record.
    const existing = await this.prisma.violation.findUnique({ where: { id: manifest.event_id }, select: { cameraId: true } });
    if (existing) {
      if (existing.cameraId !== camera.id) throw new ConflictException('event_id already used by another camera');
      return { id: manifest.event_id, status: 'duplicate' };
    }

    // 4. Store under server-generated keys, then record everything in one transaction.
    const prefix = storagePrefix(camera.id, manifest.occurred_at, manifest.event_id, randomUUID());
    const stored = [
      ...files.map((f) => ({ key: `${prefix}/${f.rule.kind.toLowerCase()}.${f.rule.ext}`, kind: f.rule.kind, mime: f.rule.mime, data: f.data, sha: f.sha256 })),
      { key: `${prefix}/manifest.json`, kind: 'MANIFEST' as const, mime: 'application/json', data: manifestBytes, sha: sha256(manifestBytes) },
    ];
    // Live demo (decision 100): tag the run; a package of an already reset run is kept, soft deleted.
    const run = await this.demo.assign(camera.id, manifest.occurred_at);
    try {
      for (const s of stored) await this.storage.write(s.key, s.data);
      const created = await this.prisma.$transaction(async (tx) => {
        const v = await tx.violation.create({
          data: {
            id: manifest.event_id,
            cameraId: camera.id,
            violationType: manifest.violation_type,
            occurredAt: manifest.occurred_at,
            trackId: manifest.track_id,
            riderCount: manifest.rider_count,
            violatorCount: manifest.violator_count,
            decisionConf: manifest.decision.mean_conf,
            plateText: manifest.plate.text,
            plateStatus: manifest.plate.status,
            plateConf: manifest.plate.consensus_conf,
            // UNREADABLE / NO_PLATE need a human (FR-14).
            reviewStatus: 'PENDING', // no violation is final without an officer (decision 74)
            speedKmhEstimate: manifest.speed_kmh_estimate,
            details: {
              vehicle_class: manifest.vehicle_class,
              vehicle_class_ratio: manifest.vehicle_class_ratio,
              decision: manifest.decision,
              model: manifest.model,
            } as Prisma.InputJsonObject,
            riders: { create: manifest.heads.map((h) => ({ label: h.label, conf: h.conf, bbox: h.bbox, position: h.position })) },
            ocrReads: { create: manifest.plate.reads.map((r) => ({ rawText: r.text, conf: r.conf, frameIndex: r.frame_index })) },
            files: { create: stored.map((s) => ({ kind: s.kind, storagePath: s.key, mimeType: s.mime, sizeBytes: BigInt(s.data.length), sha256: s.sha })) },
            demoRunId: run.demoRunId,
            ...(run.discard ? { deletedAt: new Date(), deletedById: null, deleteReason: DEMO_LATE_REASON } : {}),
          },
          include: { files: { select: { id: true, kind: true } } },
        });
        await tx.auditLog.create({
          data: {
            action: AuditAction.VIOLATION_INGESTED, actorType: 'CAMERA', entityType: 'violation', entityId: v.id, ip,
            details: { cameraId: camera.id, plateStatus: v.plateStatus, files: stored.length, ...(run.demoRunId ? { demoRunId: run.demoRunId } : {}) },
          },
        });
        if (run.discard) {
          await tx.auditLog.create({
            data: {
              action: AuditAction.DEMO_LATE_DISCARD, actorType: 'SYSTEM', entityType: 'violation', entityId: v.id, ip,
              details: { cameraId: camera.id, demoRunId: run.demoRunId, deletedBy: 'SYSTEM', reason: DEMO_LATE_REASON },
            },
          });
        }
        return v;
      });
      if (run.discard) return { id: created.id, status: 'created' }; // no notification for a discarded run
      this.realtime.emitViolationNew({
        id: created.id,
        cameraId: created.cameraId,
        occurredAt: created.occurredAt.toISOString(),
        plateText: created.plateText,
        plateStatus: created.plateStatus,
        riderCount: created.riderCount,
        violatorCount: created.violatorCount,
        reviewStatus: created.reviewStatus,
        thumbnailUrl: thumbnailUrl(created.files),
      });
      return { id: created.id, status: 'created' };
    } catch (e) {
      await this.storage.removePrefix(prefix).catch((err) => this.log.error(`cleanup of ${prefix} failed: ${err}`));
      // Two identical packages racing: the loser reports a duplicate, like a retry would.
      if (e instanceof Prisma.PrismaClientKnownRequestError && e.code === 'P2002') return { id: manifest.event_id, status: 'duplicate' };
      throw e;
    }
  }

  async heartbeat(camera: AuthCamera, input: HeartbeatInput): Promise<{ status: 'ONLINE'; lastSeenAt: string }> {
    const HOUR_MS = 3_600_000;
    const bad = (input.counts ?? []).find((c) => c.bucket_start.getTime() % HOUR_MS !== 0);
    if (bad) throw new BadRequestException(`bucket_start ${bad.bucket_start.toISOString()} is not aligned to a full hour`);
    const now = new Date();
    await this.prisma.$transaction([
      this.prisma.camera.update({ where: { id: camera.id }, data: { lastSeenAt: now, status: 'ONLINE' } }),
      // Counts are absolute per hour bucket, so a repeated heartbeat never double counts.
      ...(input.counts ?? []).map((c) =>
        this.prisma.trafficCount.upsert({
          where: { cameraId_bucketStart: { cameraId: camera.id, bucketStart: c.bucket_start } },
          create: { cameraId: camera.id, bucketStart: c.bucket_start, motorcycleCount: c.motorcycle_count, bicycleCount: c.bicycle_count },
          update: { motorcycleCount: c.motorcycle_count, bicycleCount: c.bicycle_count },
        }),
      ),
    ]);
    this.realtime.emitCameraStatus({ cameraId: camera.id, status: 'ONLINE', fps: input.fps ?? null, lastSeenAt: now.toISOString() });
    return { status: 'ONLINE', lastSeenAt: now.toISOString() };
  }
}

export function evidenceUrl(fileId: string): string {
  return `/api/v1/evidence/${fileId}`;
}

export function thumbnailUrl(files: { id: string; kind: string }[]): string | null {
  const f = files.find((x) => x.kind === 'ANNOTATED') ?? files.find((x) => x.kind === 'ORIGINAL');
  return f ? evidenceUrl(f.id) : null;
}
