import { BadRequestException, Injectable, NotFoundException } from '@nestjs/common';
import { Prisma } from '../generated/prisma/client.js';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthUser } from '../auth/decorators.js';
import { isValidPlate, PLATE_COUNTRY, type PlateFormat } from '../common/plate.js';
import { evidenceUrl, thumbnailUrl } from '../ingest/ingest.service.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { RealtimeGateway } from '../realtime/realtime.gateway.js';
import type { DeleteViolationDto, ReviewDto, ViolationQueryDto } from './violations.dto.js';

type PlateSource = 'OCR_ACCEPTED' | 'OFFICER_CORRECTED' | 'OFFICER_ENTERED';

/**
 * Confirmed plate and its source for a review decision (decisions 74, 79). Pure.
 * CONFIRMED: plateText, else the OCR suggestion; no plate at all is an error (use PLATE_UNIDENTIFIED).
 * The plate must follow the rules of the camera's country (decision 96).
 */
export function finalPlate(
  dto: Pick<ReviewDto, 'decision' | 'plateText'>,
  v: { plateText: string | null; plateStatus: string },
  plateFormat: PlateFormat = 'TR',
): { confirmedPlate: string | null; plateSource: PlateSource | null } {
  if (dto.decision !== 'CONFIRMED') {
    if (dto.plateText) throw new BadRequestException(`plateText is only accepted with decision CONFIRMED`);
    return { confirmedPlate: null, plateSource: null };
  }
  const suggestion = v.plateStatus === 'READ' ? v.plateText : null;
  const plate = dto.plateText || suggestion;
  if (!plate) throw new BadRequestException('CONFIRMED needs a plate; use PLATE_UNIDENTIFIED if it cannot be read');
  if (!isValidPlate(plate, plateFormat)) throw new BadRequestException(`"${plate}" is not a valid ${PLATE_COUNTRY[plateFormat]} plate`);
  const source: PlateSource = suggestion === null ? 'OFFICER_ENTERED' : plate === suggestion ? 'OCR_ACCEPTED' : 'OFFICER_CORRECTED';
  return { confirmedPlate: plate, plateSource: source };
}

const LIST_SELECT = {
  id: true, cameraId: true, violationType: true, occurredAt: true, trackId: true, riderCount: true,
  violatorCount: true, decisionConf: true, plateText: true, plateStatus: true, plateConf: true,
  reviewStatus: true, confirmedPlate: true, plateSource: true, createdAt: true,
  files: { select: { id: true, kind: true }, where: { purgedAt: null } },
} as const satisfies Prisma.ViolationSelect;

@Injectable()
export class ViolationsService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly audit: AuditService,
    private readonly realtime: RealtimeGateway,
  ) {}

  /** Soft-deleted violations are hidden everywhere (9.5). */
  private static visible(id?: string): Prisma.ViolationWhereInput {
    return { ...(id ? { id } : {}), deletedAt: null };
  }

  async list(q: ViolationQueryDto) {
    const where: Prisma.ViolationWhereInput = {
      ...ViolationsService.visible(),
      cameraId: q.cameraId,
      plateStatus: q.plateStatus,
      reviewStatus: q.reviewStatus,
      confirmedPlate: q.plate,
      occurredAt: q.from || q.to ? { gte: q.from, lte: q.to } : undefined,
    };
    const [total, rows] = await this.prisma.$transaction([
      this.prisma.violation.count({ where }),
      this.prisma.violation.findMany({
        where, select: LIST_SELECT, orderBy: { occurredAt: q.order ?? 'desc' }, skip: (q.page - 1) * q.pageSize, take: q.pageSize,
      }),
    ]);
    return {
      total, page: q.page, pageSize: q.pageSize,
      items: rows.map(({ files, ...v }) => ({ ...v, needsManualReview: v.reviewStatus === 'PENDING', thumbnailUrl: thumbnailUrl(files) })),
    };
  }

  async detail(id: string, user: AuthUser, ip: string | null) {
    const v = await this.prisma.violation.findFirst({
      where: ViolationsService.visible(id),
      include: {
        riders: { select: { label: true, conf: true, bbox: true, position: true } },
        ocrReads: { select: { frameIndex: true, rawText: true, correctedText: true, conf: true } },
        files: { select: { id: true, kind: true, mimeType: true, sizeBytes: true, sha256: true, createdAt: true, purgedAt: true } },
        reviewedBy: { select: { id: true, fullName: true } },
        camera: { select: { id: true, name: true, location: true, plateFormat: true } },
      },
    });
    if (!v) throw new NotFoundException('violation not found');
    await this.audit.log({ action: AuditAction.VIOLATION_VIEWED, actorType: 'USER', userId: user.id, entityType: 'violation', entityId: id, ip });
    const { deletedAt: _d, deletedById: _b, deleteReason: _r, reviewedById: _rv, ...rest } = v;
    return {
      ...rest,
      needsManualReview: v.reviewStatus === 'PENDING',
      // Storage paths stay on the server; clients get the authorised URL only (decision 50).
      files: v.files.map((f) => ({ ...f, sizeBytes: Number(f.sizeBytes), url: f.purgedAt ? null : evidenceUrl(f.id) })),
    };
  }

  async review(id: string, dto: ReviewDto, user: AuthUser, ip: string | null) {
    const v = await this.prisma.violation.findFirst({
      where: ViolationsService.visible(id),
      select: { id: true, cameraId: true, plateText: true, plateStatus: true, camera: { select: { plateFormat: true } } },
    });
    if (!v) throw new NotFoundException('violation not found');
    const { confirmedPlate, plateSource } = finalPlate(dto, v, v.camera.plateFormat);
    const updated = await this.prisma.violation.update({
      where: { id },
      data: {
        reviewStatus: dto.decision, reviewedById: user.id, reviewedAt: new Date(), reviewNote: dto.note ?? null,
        confirmedPlate, plateSource,
      },
      select: { id: true, reviewStatus: true, plateText: true, confirmedPlate: true, plateSource: true, reviewedAt: true, reviewNote: true },
    });
    await this.audit.log({
      action: AuditAction.VIOLATION_REVIEWED, actorType: 'USER', userId: user.id, entityType: 'violation', entityId: id, ip,
      details: { decision: dto.decision, ocrSuggestion: v.plateText, confirmedPlate, plateSource },
    });
    this.realtime.emitViolationUpdated(v.cameraId, {
      id, reviewStatus: updated.reviewStatus, plateText: updated.plateText, confirmedPlate: updated.confirmedPlate, deleted: false,
    });
    return updated;
  }

  async softDelete(id: string, dto: DeleteViolationDto, user: AuthUser, ip: string | null) {
    const v = await this.prisma.violation.findFirst({ where: ViolationsService.visible(id), select: { id: true, cameraId: true } });
    if (!v) throw new NotFoundException('violation not found');
    await this.prisma.violation.update({ where: { id }, data: { deletedAt: new Date(), deletedById: user.id, deleteReason: dto.reason } });
    await this.audit.log({
      action: AuditAction.VIOLATION_DELETED, actorType: 'USER', userId: user.id, entityType: 'violation', entityId: id, ip,
      details: { reason: dto.reason },
    });
    this.realtime.emitViolationUpdated(v.cameraId, { id, deleted: true });
    return { id, deleted: true };
  }
}
