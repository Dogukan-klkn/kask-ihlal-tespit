import { BadRequestException, Controller, Get, Inject, Injectable, Module, Query } from '@nestjs/common';
import { Type } from 'class-transformer';
import { IsDate, IsOptional } from 'class-validator';
import { Prisma } from '../generated/prisma/client.js';
import { ENV, type Env } from '../config/env.js';
import { PrismaService } from '../prisma/prisma.service.js';

export class StatsRangeDto {
  /** Defaults: from = start of today, to = now, both in STATS_TIMEZONE. */
  @IsOptional() @Type(() => Date) @IsDate() from?: Date;
  @IsOptional() @Type(() => Date) @IsDate() to?: Date;
}

// Statistics count real violations: soft-deleted and REJECTED (false alarm) ones are left out.
// Official counts: violations an officer confirmed, with or without a readable plate (decisions 74, 79).
const COUNTED = Prisma.sql`v.deleted_at IS NULL AND v.review_status IN ('CONFIRMED', 'PLATE_UNIDENTIFIED')`;
const VISIBLE = Prisma.sql`v.deleted_at IS NULL`;

export function ratio(part: number, whole: number): number | null {
  return whole > 0 ? Math.round((part / whole) * 10_000) / 10_000 : null;
}

@Injectable()
export class StatsService {
  constructor(
    @Inject(ENV) private readonly env: Env,
    private readonly prisma: PrismaService,
  ) {}

  async range(q: StatsRangeDto): Promise<{ from: Date; to: Date }> {
    const to = q.to ?? new Date();
    let from = q.from;
    if (!from) {
      const [row] = await this.prisma.$queryRaw<{ start: Date }[]>`
        SELECT (date_trunc('day', now() AT TIME ZONE ${this.env.statsTimezone}) AT TIME ZONE ${this.env.statsTimezone}) AS start`;
      from = row.start;
    }
    if (from > to) throw new BadRequestException('from must not be after to');
    return { from, to };
  }

  /**
   * FR-33. Official violation numbers count only officer-confirmed violations; pending and rejected
   * ones are reported separately. OCR quality (decision 74): ocrReadRate = share of detected
   * violations the edge read (READ); ocrAcceptedRate = share of reviewed READ suggestions an
   * officer confirmed unchanged, i.e. the field accuracy of the plate reader.
   */
  async summary(q: StatsRangeDto) {
    const { from, to } = await this.range(q);
    const [[v], [t]] = await Promise.all([
      this.prisma.$queryRaw<{ detected: bigint; confirmed: bigint; unidentified: bigint; pending: bigint; rejected: bigint;
        read: bigint; read_reviewed: bigint; ocr_accepted: bigint }[]>`
        SELECT count(*) AS detected,
               count(*) FILTER (WHERE v.review_status IN ('CONFIRMED', 'PLATE_UNIDENTIFIED')) AS confirmed,
               count(*) FILTER (WHERE v.review_status = 'PLATE_UNIDENTIFIED') AS unidentified,
               count(*) FILTER (WHERE v.review_status IN ('PENDING', 'NONE')) AS pending,
               count(*) FILTER (WHERE v.review_status = 'REJECTED') AS rejected,
               count(*) FILTER (WHERE v.plate_status = 'READ') AS read,
               count(*) FILTER (WHERE v.plate_status = 'READ'
                                  AND v.review_status IN ('CONFIRMED', 'PLATE_UNIDENTIFIED', 'REJECTED')) AS read_reviewed,
               count(*) FILTER (WHERE v.plate_source = 'OCR_ACCEPTED') AS ocr_accepted
        FROM violations v WHERE ${VISIBLE} AND v.occurred_at >= ${from} AND v.occurred_at <= ${to}`,
      this.prisma.$queryRaw<{ motorcycles: bigint | null; bicycles: bigint | null }[]>`
        SELECT sum(motorcycle_count) AS motorcycles, sum(bicycle_count) AS bicycles
        FROM traffic_counts WHERE bucket_start >= ${from} AND bucket_start <= ${to}`,
    ]);
    const confirmed = Number(v.confirmed);
    const motorcycles = Number(t.motorcycles ?? 0);
    return {
      from, to, timezone: this.env.statsTimezone,
      totalViolations: confirmed,
      detectedViolations: Number(v.detected),
      pendingReview: Number(v.pending),
      rejectedViolations: Number(v.rejected),
      plateUnidentified: Number(v.unidentified),
      motorcycleCount: motorcycles,
      bicycleCount: Number(t.bicycles ?? 0),
      violationRate: ratio(confirmed, motorcycles),
      ocrReadRate: ratio(Number(v.read), Number(v.detected)),
      ocrAcceptedRate: ratio(Number(v.ocr_accepted), Number(v.read_reviewed)),
    };
  }

  /** Violations per hour of day (0-23) in STATS_TIMEZONE; hours without violations are 0. */
  async byHour(q: StatsRangeDto) {
    const { from, to } = await this.range(q);
    const rows = await this.prisma.$queryRaw<{ hour: number; count: bigint }[]>`
      SELECT extract(hour FROM v.occurred_at AT TIME ZONE ${this.env.statsTimezone})::int AS hour, count(*) AS count
      FROM violations v WHERE ${COUNTED} AND v.occurred_at >= ${from} AND v.occurred_at <= ${to}
      GROUP BY 1`;
    const byHour = new Map(rows.map((r) => [r.hour, Number(r.count)]));
    return { from, to, timezone: this.env.statsTimezone, hours: Array.from({ length: 24 }, (_, h) => ({ hour: h, count: byHour.get(h) ?? 0 })) };
  }

  async byCamera(q: StatsRangeDto) {
    const { from, to } = await this.range(q);
    const rows = await this.prisma.$queryRaw<{ camera_id: string; name: string; violations: bigint; motorcycles: bigint | null }[]>`
      SELECT c.id AS camera_id, c.name,
             (SELECT count(*) FROM violations v WHERE v.camera_id = c.id AND ${COUNTED}
                AND v.occurred_at >= ${from} AND v.occurred_at <= ${to}) AS violations,
             (SELECT sum(t.motorcycle_count) FROM traffic_counts t WHERE t.camera_id = c.id
                AND t.bucket_start >= ${from} AND t.bucket_start <= ${to}) AS motorcycles
      FROM cameras c ORDER BY c.id`;
    return {
      from, to,
      cameras: rows.map((r) => ({
        cameraId: r.camera_id, name: r.name, violations: Number(r.violations), motorcycleCount: Number(r.motorcycles ?? 0),
        violationRate: ratio(Number(r.violations), Number(r.motorcycles ?? 0)),
      })),
    };
  }
}

// PROJE.md 9.2 / 9.3: statistics are open to every role.
@Controller('stats')
export class StatsController {
  constructor(private readonly stats: StatsService) {}

  @Get('summary') summary(@Query() q: StatsRangeDto) { return this.stats.summary(q); }
  @Get('by-hour') byHour(@Query() q: StatsRangeDto) { return this.stats.byHour(q); }
  @Get('by-camera') byCamera(@Query() q: StatsRangeDto) { return this.stats.byCamera(q); }
}

@Module({ controllers: [StatsController], providers: [StatsService] })
export class StatsModule {}
