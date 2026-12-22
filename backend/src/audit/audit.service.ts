import { Injectable } from '@nestjs/common';
import { Prisma } from '../generated/prisma/client.js';
import { PrismaService } from '../prisma/prisma.service.js';

export const AuditAction = {
  LOGIN_SUCCESS: 'LOGIN_SUCCESS',
  LOGIN_FAILED: 'LOGIN_FAILED',
  USER_CREATED: 'USER_CREATED',
  USER_UPDATED: 'USER_UPDATED',
  CAMERA_CREATED: 'CAMERA_CREATED',
  CAMERA_UPDATED: 'CAMERA_UPDATED',
  CAMERA_KEY_ROTATED: 'CAMERA_KEY_ROTATED',
  LOGIN_RATE_LIMITED: 'LOGIN_RATE_LIMITED',
  VIOLATION_INGESTED: 'VIOLATION_INGESTED',
  VIOLATION_INGEST_REJECTED: 'VIOLATION_INGEST_REJECTED',
  VIOLATION_VIEWED: 'VIOLATION_VIEWED',
  VIOLATION_REVIEWED: 'VIOLATION_REVIEWED',
  VIOLATION_DELETED: 'VIOLATION_DELETED',
  EVIDENCE_ACCESSED: 'EVIDENCE_ACCESSED',
  EVIDENCE_VERIFIED: 'EVIDENCE_VERIFIED',
  RETENTION_PURGE: 'RETENTION_PURGE',
  // Live demo (decision 100, DEMO_MODE only)
  DEMO_START: 'DEMO_START',
  DEMO_RESTART: 'DEMO_RESTART',
  DEMO_RESET: 'DEMO_RESET',
  DEMO_AUTO_STOP: 'DEMO_AUTO_STOP',
  DEMO_LATE_DISCARD: 'DEMO_LATE_DISCARD',
} as const;
export type AuditActionName = (typeof AuditAction)[keyof typeof AuditAction];

export interface AuditEntry {
  action: AuditActionName;
  actorType: 'USER' | 'CAMERA' | 'SYSTEM';
  userId?: string | null;
  entityType?: string;
  entityId?: string;
  ip?: string | null;
  details?: Prisma.InputJsonObject;
}

export interface AuditQuery {
  action?: string;
  userId?: string;
  entityType?: string;
  entityId?: string;
  from?: Date;
  to?: Date;
  page: number;
  pageSize: number;
}

/** Append-only audit log (PROJE.md 9.5). There is deliberately no update or delete method. */
@Injectable()
export class AuditService {
  constructor(private readonly prisma: PrismaService) {}

  async log(entry: AuditEntry): Promise<void> {
    await this.prisma.auditLog.create({
      data: {
        action: entry.action,
        actorType: entry.actorType,
        userId: entry.userId ?? null,
        entityType: entry.entityType ?? null,
        entityId: entry.entityId ?? null,
        ip: entry.ip ?? null,
        details: entry.details ?? {},
      },
    });
  }

  async list(q: AuditQuery) {
    const where: Prisma.AuditLogWhereInput = {
      action: q.action,
      userId: q.userId,
      entityType: q.entityType,
      entityId: q.entityId,
      at: q.from || q.to ? { gte: q.from, lte: q.to } : undefined,
    };
    const [total, rows] = await this.prisma.$transaction([
      this.prisma.auditLog.count({ where }),
      this.prisma.auditLog.findMany({
        where,
        orderBy: { id: 'desc' },
        skip: (q.page - 1) * q.pageSize,
        take: q.pageSize,
      }),
    ]);
    // BigInt ids are not JSON-serialisable; they are returned as strings.
    return { total, page: q.page, pageSize: q.pageSize, items: rows.map((r) => ({ ...r, id: r.id.toString() })) };
  }
}
