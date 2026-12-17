import { BadRequestException, Controller, Get, Injectable, Module, Query } from '@nestjs/common';
import { Transform } from 'class-transformer';
import { IsString, MaxLength, MinLength } from 'class-validator';
import { Roles } from '../auth/decorators.js';
import { PageQuery } from '../common/pagination.js';
import { normalizePlate } from '../common/plate.js';
import { thumbnailUrl } from '../ingest/ingest.service.js';
import { PrismaService } from '../prisma/prisma.service.js';

export class PlateSearchDto extends PageQuery {
  /** "34 abc 12", "34-ABC-12" and "34ABC12" are the same search (11.3). */
  @Transform(({ value }) => (typeof value === 'string' ? normalizePlate(value) : value))
  @IsString() @MinLength(2) @MaxLength(16)
  q: string;
}

@Injectable()
export class SearchService {
  constructor(private readonly prisma: PrismaService) {}

  /**
   * Past violations of a plate (FR-32). Only violations are stored, so only violations can be
   * found (12). Prefix match, so a partly known plate ("34ABC") also works. Only plates an officer
   * confirmed are searchable: an unconfirmed OCR suggestion may be someone else's plate (decision 81).
   */
  async plates(q: PlateSearchDto) {
    if (!q.q) throw new BadRequestException('q must contain letters or digits');
    const where = { deletedAt: null, reviewStatus: 'CONFIRMED' as const, confirmedPlate: { startsWith: q.q } };
    const [total, rows] = await this.prisma.$transaction([
      this.prisma.violation.count({ where }),
      this.prisma.violation.findMany({
        where,
        orderBy: { occurredAt: 'desc' },
        skip: (q.page - 1) * q.pageSize,
        take: q.pageSize,
        select: {
          id: true, cameraId: true, occurredAt: true, confirmedPlate: true, plateSource: true, plateStatus: true, riderCount: true,
          violatorCount: true, reviewStatus: true, files: { select: { id: true, kind: true }, where: { purgedAt: null } },
        },
      }),
    ]);
    return { query: q.q, total, page: q.page, pageSize: q.pageSize, items: rows.map(({ files, ...v }) => ({ ...v, thumbnailUrl: thumbnailUrl(files) })) };
  }
}

@Controller('search')
export class SearchController {
  constructor(private readonly search: SearchService) {}

  @Get('plates')
  @Roles('ADMIN', 'OPERATOR')
  plates(@Query() q: PlateSearchDto) {
    return this.search.plates(q);
  }
}

@Module({ controllers: [SearchController], providers: [SearchService] })
export class SearchModule {}
