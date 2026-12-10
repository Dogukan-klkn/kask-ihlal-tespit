import { Body, Controller, HttpCode, Inject, Ip, Post, Req, Res, UseGuards, UseInterceptors, UploadedFiles } from '@nestjs/common';
import { FileFieldsInterceptor } from '@nestjs/platform-express';
import { Type } from 'class-transformer';
import { ArrayMaxSize, IsArray, IsDate, IsInt, IsNumber, IsOptional, Max, Min, ValidateNested } from 'class-validator';
import type { Request, Response } from 'express';
import { Public } from '../auth/decorators.js';
import { CameraKeyGuard, type AuthCamera } from '../cameras/camera-key.guard.js';
import { FILE_RULES } from './evidence-files.js';
import { IngestService } from './ingest.service.js';

class HourCount {
  @Type(() => Date) @IsDate()
  bucket_start: Date;

  @IsInt() @Min(0) @Max(1_000_000)
  motorcycle_count: number;

  @IsInt() @Min(0) @Max(1_000_000)
  bicycle_count: number;
}

export class HeartbeatDto {
  @IsOptional() @IsNumber() @Min(0) @Max(1000)
  fps?: number;

  @IsOptional() @IsArray() @ArrayMaxSize(48) @ValidateNested({ each: true }) @Type(() => HourCount)
  counts?: HourCount[];
}

type Uploads = Record<string, Express.Multer.File[] | undefined>;

/** Edge -> backend (PROJE.md 8.4). Authenticated by X-Camera-Key, not by a user JWT. */
@Controller('ingest')
@Public()
@UseGuards(CameraKeyGuard)
export class IngestController {
  constructor(@Inject(IngestService) private readonly ingest: IngestService) {}

  @Post('violations')
  @UseInterceptors(
    // Storage and limits come from MulterModule in IngestModule (read from ENV at start-up).
    FileFieldsInterceptor(FILE_RULES.map((r) => ({ name: r.field, maxCount: 1 }))),
  )
  async violations(
    @Req() req: Request & { camera: AuthCamera },
    @UploadedFiles() files: Uploads | undefined,
    @Body('manifest') manifest: string | undefined,
    @Ip() ip: string,
    @Res({ passthrough: true }) res: Response,
  ) {
    const buffers = Object.fromEntries(Object.entries(files ?? {}).map(([k, v]) => [k, v?.map((f) => f.buffer)]));
    const result = await this.ingest.ingest(req.camera, manifest, buffers, ip ?? null);
    res.status(result.status === 'created' ? 201 : 200);
    return result;
  }

  @Post('heartbeat')
  @HttpCode(200)
  heartbeat(@Req() req: Request & { camera: AuthCamera }, @Body() dto: HeartbeatDto) {
    return this.ingest.heartbeat(req.camera, dto);
  }
}
