import { CanActivate, ExecutionContext, Injectable, UnauthorizedException } from '@nestjs/common';
import type { PlateFormat } from '../common/plate.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { hashApiKey, looksLikeApiKey } from './api-key.js';

export const CAMERA_KEY_HEADER = 'x-camera-key';

export interface AuthCamera {
  id: string;
  name: string;
  plateFormat: PlateFormat;
}

/**
 * Edge -> backend routes (PROJE.md 8.4, FR-22): the X-Camera-Key header identifies the camera.
 * Use together with @Public() so the user JWT guard is skipped.
 */
@Injectable()
export class CameraKeyGuard implements CanActivate {
  constructor(private readonly prisma: PrismaService) {}

  async canActivate(ctx: ExecutionContext): Promise<boolean> {
    const req = ctx.switchToHttp().getRequest();
    const key = req.headers?.[CAMERA_KEY_HEADER];
    if (!looksLikeApiKey(key)) throw new UnauthorizedException('missing or malformed camera key');
    const camera = await this.prisma.camera.findUnique({
      where: { apiKeyHash: hashApiKey(key) },
      select: { id: true, name: true, plateFormat: true },
    });
    if (!camera) throw new UnauthorizedException('unknown camera key');
    req.camera = camera satisfies AuthCamera;
    return true;
  }
}
