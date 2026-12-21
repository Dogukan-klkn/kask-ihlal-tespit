import { ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { Prisma } from '../generated/prisma/client.js';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthUser } from '../auth/decorators.js';
import { PrismaService } from '../prisma/prisma.service.js';
import { generateApiKey, hashApiKey } from './api-key.js';
import type { CreateCameraDto, UpdateCameraDto } from './cameras.dto.js';

// Never select api_key_hash into a response.
export const CAMERA_PUBLIC = {
  id: true, name: true, location: true, streamUrl: true, config: true, lastSeenAt: true, status: true, plateFormat: true,
} as const;

/** What the live monitor needs (decision 53): no config, no key material. */
export const CAMERA_LIVE = { id: true, name: true, location: true, streamUrl: true, status: true, lastSeenAt: true } as const;

@Injectable()
export class CamerasService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly audit: AuditService,
  ) {}

  list() {
    return this.prisma.camera.findMany({ select: CAMERA_PUBLIC, orderBy: { id: 'asc' } });
  }

  live() {
    return this.prisma.camera.findMany({ select: CAMERA_LIVE, orderBy: { id: 'asc' } });
  }

  /** The plain API key is returned only here and on rotation; it cannot be recovered later. */
  async create(dto: CreateCameraDto, actor: AuthUser, ip: string | null) {
    const apiKey = generateApiKey();
    try {
      const camera = await this.prisma.camera.create({
        data: {
          id: dto.id, name: dto.name, location: dto.location, streamUrl: dto.streamUrl, plateFormat: dto.plateFormat,
          config: (dto.config ?? {}) as Prisma.InputJsonObject, apiKeyHash: hashApiKey(apiKey),
        },
        select: CAMERA_PUBLIC,
      });
      await this.audit.log({
        action: AuditAction.CAMERA_CREATED, actorType: 'USER', userId: actor.id,
        entityType: 'camera', entityId: camera.id, ip, details: { name: camera.name },
      });
      return { camera, apiKey };
    } catch (e) {
      if (e instanceof Prisma.PrismaClientKnownRequestError && e.code === 'P2002') {
        throw new ConflictException(`camera ${dto.id} already exists`);
      }
      throw e;
    }
  }

  async update(id: string, dto: UpdateCameraDto, actor: AuthUser, ip: string | null) {
    const exists = await this.prisma.camera.findUnique({ where: { id }, select: { id: true } });
    if (!exists) throw new NotFoundException('camera not found');
    const apiKey = dto.rotateKey ? generateApiKey() : undefined;
    const camera = await this.prisma.camera.update({
      where: { id },
      data: {
        name: dto.name, location: dto.location, streamUrl: dto.streamUrl, plateFormat: dto.plateFormat,
        config: dto.config as Prisma.InputJsonObject | undefined,
        apiKeyHash: apiKey ? hashApiKey(apiKey) : undefined,
      },
      select: CAMERA_PUBLIC,
    });
    const changed = ['name', 'location', 'streamUrl', 'config', 'plateFormat'].filter((k) => dto[k as keyof UpdateCameraDto] !== undefined);
    if (changed.length) {
      await this.audit.log({
        action: AuditAction.CAMERA_UPDATED, actorType: 'USER', userId: actor.id,
        entityType: 'camera', entityId: id, ip, details: { changed },
      });
    }
    if (apiKey) {
      await this.audit.log({
        action: AuditAction.CAMERA_KEY_ROTATED, actorType: 'USER', userId: actor.id, entityType: 'camera', entityId: id, ip,
      });
    }
    return apiKey ? { camera, apiKey } : { camera };
  }
}
