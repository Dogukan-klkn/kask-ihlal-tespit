import { Controller, Get, Headers, Ip, Param, ParseUUIDPipe, Res } from '@nestjs/common';
import type { Response } from 'express';
import { pipeline } from 'node:stream/promises';
import { CurrentUser, Roles, type AuthUser } from '../auth/decorators.js';
import { EvidenceStorage } from '../storage/storage.js';
import { EvidenceService } from './evidence.service.js';
import { parseRange } from './range.js';

/** The only way evidence files leave the server (decision 50): JWT + role + audit. */
@Controller('evidence')
export class EvidenceController {
  constructor(
    private readonly evidence: EvidenceService,
    private readonly storage: EvidenceStorage,
  ) {}

  @Get(':fileId')
  @Roles('ADMIN', 'OPERATOR')
  async serve(
    @Param('fileId', ParseUUIDPipe) fileId: string,
    @Headers('range') rangeHeader: string | undefined,
    @CurrentUser() user: AuthUser,
    @Ip() ip: string,
    @Res() res: Response,
  ): Promise<void> {
    const f = await this.evidence.find(fileId);
    const size = await this.storage.size(f.storagePath);
    const range = parseRange(rangeHeader, size);
    // A video player issues many range requests; audit the opening one (no range or from byte 0).
    if (range === null || (range !== 'unsatisfiable' && range.start === 0)) await this.evidence.logAccess(f, user, ip ?? null);

    res.setHeader('Content-Type', f.mimeType);
    res.setHeader('Cache-Control', 'private, no-store');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Content-Disposition', `inline; filename="${f.kind.toLowerCase()}-${f.id}"`);
    res.setHeader('Accept-Ranges', 'bytes');
    if (range === 'unsatisfiable') {
      res.status(416).setHeader('Content-Range', `bytes */${size}`);
      res.end();
      return;
    }
    if (range) {
      res.status(206);
      res.setHeader('Content-Range', `bytes ${range.start}-${range.end}/${size}`);
      res.setHeader('Content-Length', String(range.end - range.start + 1));
      await pipeline(this.storage.read(f.storagePath, range), res);
      return;
    }
    res.status(200).setHeader('Content-Length', String(size));
    await pipeline(this.storage.read(f.storagePath), res);
  }

  @Get(':fileId/verify')
  @Roles('ADMIN', 'AUDITOR')
  verify(@Param('fileId', ParseUUIDPipe) fileId: string, @CurrentUser() user: AuthUser, @Ip() ip: string) {
    return this.evidence.verify(fileId, user, ip ?? null);
  }
}
