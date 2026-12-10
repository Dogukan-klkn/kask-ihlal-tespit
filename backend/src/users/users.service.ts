import { BadRequestException, ConflictException, Injectable, NotFoundException } from '@nestjs/common';
import { Prisma } from '../generated/prisma/client.js';
import { AuditAction, AuditService } from '../audit/audit.service.js';
import type { AuthUser } from '../auth/decorators.js';
import { hashPassword } from '../auth/password.js';
import { PrismaService } from '../prisma/prisma.service.js';
import type { CreateUserDto, UpdateUserDto } from './users.dto.js';

// Never select password_hash into a response.
export const USER_PUBLIC = { id: true, email: true, fullName: true, role: true, isActive: true, createdAt: true } as const;

@Injectable()
export class UsersService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly audit: AuditService,
  ) {}

  async list(page: number, pageSize: number) {
    const [total, items] = await this.prisma.$transaction([
      this.prisma.user.count(),
      this.prisma.user.findMany({ select: USER_PUBLIC, orderBy: { createdAt: 'asc' }, skip: (page - 1) * pageSize, take: pageSize }),
    ]);
    return { total, page, pageSize, items };
  }

  async create(dto: CreateUserDto, actor: AuthUser, ip: string | null) {
    try {
      const user = await this.prisma.user.create({
        data: { email: dto.email, fullName: dto.fullName, role: dto.role, passwordHash: await hashPassword(dto.password) },
        select: USER_PUBLIC,
      });
      await this.audit.log({
        action: AuditAction.USER_CREATED, actorType: 'USER', userId: actor.id, entityType: 'user',
        entityId: user.id, ip, details: { email: user.email, role: user.role },
      });
      return user;
    } catch (e) {
      if (e instanceof Prisma.PrismaClientKnownRequestError && e.code === 'P2002') {
        throw new ConflictException('a user with this e-mail already exists');
      }
      throw e;
    }
  }

  async update(id: string, dto: UpdateUserDto, actor: AuthUser, ip: string | null) {
    const existing = await this.prisma.user.findUnique({ where: { id }, select: USER_PUBLIC });
    if (!existing) throw new NotFoundException('user not found');
    // An Admin cannot lock themselves out (the only way back would be the database).
    if (id === actor.id && (dto.isActive === false || (dto.role && dto.role !== 'ADMIN'))) {
      throw new BadRequestException('you cannot deactivate or demote your own account');
    }
    const data: Prisma.UserUpdateInput = {
      fullName: dto.fullName, role: dto.role, isActive: dto.isActive,
      passwordHash: dto.password ? await hashPassword(dto.password) : undefined,
    };
    const user = await this.prisma.user.update({ where: { id }, data, select: USER_PUBLIC });
    const changed = Object.entries({ fullName: dto.fullName, role: dto.role, isActive: dto.isActive })
      .filter(([, v]) => v !== undefined)
      .reduce<Record<string, unknown>>((acc, [k, v]) => ({ ...acc, [k]: v }), {});
    await this.audit.log({
      action: AuditAction.USER_UPDATED, actorType: 'USER', userId: actor.id, entityType: 'user', entityId: id, ip,
      details: { ...changed, passwordChanged: Boolean(dto.password) } as Prisma.InputJsonObject,
    });
    return user;
  }
}
