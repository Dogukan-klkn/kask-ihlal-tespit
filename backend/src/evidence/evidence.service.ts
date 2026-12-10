import { GoneException, Injectable, NotFoundException } from '@nestjs/common';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthUser } from '../auth/decorators.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { EvidenceStorage } from '../storage/storage.js';

@Injectable()
export class EvidenceService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly storage: EvidenceStorage,
    private readonly audit: AuditService,
  ) {}

  /** Evidence of soft-deleted violations is hidden like the violation itself; purged files are gone. */
  async find(fileId: string) {
    const f = await this.prisma.evidenceFile.findFirst({
      where: { id: fileId, violation: { deletedAt: null } },
      select: { id: true, violationId: true, kind: true, storagePath: true, mimeType: true, sha256: true, purgedAt: true },
    });
    if (!f) throw new NotFoundException('evidence file not found');
    if (f.purgedAt) throw new GoneException('evidence file was removed by the retention policy');
    return f;
  }

  async logAccess(file: { id: string; violationId: string; kind: string }, user: AuthUser, ip: string | null) {
    await this.audit.log({
      action: AuditAction.EVIDENCE_ACCESSED, actorType: 'USER', userId: user.id, entityType: 'evidence_file', entityId: file.id, ip,
      details: { violationId: file.violationId, kind: file.kind },
    });
  }

  /** FR-27: recompute the stored file's SHA-256 and compare with the value saved at ingest. */
  async verify(fileId: string, user: AuthUser, ip: string | null) {
    const f = await this.prisma.evidenceFile.findFirst({
      where: { id: fileId, violation: { deletedAt: null } },
      select: { id: true, violationId: true, kind: true, storagePath: true, sha256: true, purgedAt: true },
    });
    if (!f) throw new NotFoundException('evidence file not found');
    let actual: string | null = null;
    let error: string | undefined;
    if (!f.purgedAt) {
      try {
        actual = await this.storage.sha256(f.storagePath);
      } catch {
        error = 'file missing from storage';
      }
    }
    const result = {
      fileId: f.id, violationId: f.violationId, kind: f.kind, expected: f.sha256, actual,
      match: f.purgedAt ? null : actual === f.sha256, purged: Boolean(f.purgedAt), ...(error ? { error } : {}),
      checkedAt: new Date().toISOString(),
    };
    await this.audit.log({
      action: AuditAction.EVIDENCE_VERIFIED, actorType: 'USER', userId: user.id, entityType: 'evidence_file', entityId: f.id, ip,
      details: { match: result.match, purged: result.purged },
    });
    return result;
  }
}
