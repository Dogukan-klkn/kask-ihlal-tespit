import { Body, Controller, Get, Ip, Param, Patch, Post } from '@nestjs/common';
import { CurrentUser, Roles, type AuthUser } from '../auth/decorators.js';
import { CreateCameraDto, UpdateCameraDto } from './cameras.dto.js';
import { CamerasService } from './cameras.service.js';

@Controller('cameras')
@Roles('ADMIN')
export class CamerasController {
  constructor(private readonly cameras: CamerasService) {}

  @Get()
  list() {
    return this.cameras.list();
  }

  /** Read-only camera list for live monitoring and filters (PROJE.md 9.2 "Canlı izleme", decision 53). */
  @Get('live')
  @Roles('ADMIN', 'OPERATOR')
  live() {
    return this.cameras.live();
  }

  @Post()
  create(@Body() dto: CreateCameraDto, @CurrentUser() actor: AuthUser, @Ip() ip: string) {
    return this.cameras.create(dto, actor, ip ?? null);
  }

  @Patch(':id')
  update(@Param('id') id: string, @Body() dto: UpdateCameraDto, @CurrentUser() actor: AuthUser, @Ip() ip: string) {
    return this.cameras.update(id, dto, actor, ip ?? null);
  }
}
