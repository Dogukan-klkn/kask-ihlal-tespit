import { Body, Controller, Delete, Get, Ip, Param, ParseUUIDPipe, Patch, Query } from '@nestjs/common';
import { CurrentUser, Roles, type AuthUser } from '../auth/decorators.js';
import { DeleteViolationDto, ReviewDto, ViolationQueryDto } from './violations.dto.js';
import { ViolationsService } from './violations.service.js';

@Controller('violations')
export class ViolationsController {
  constructor(private readonly violations: ViolationsService) {}

  @Get()
  @Roles('ADMIN', 'OPERATOR')
  list(@Query() q: ViolationQueryDto) {
    return this.violations.list(q);
  }

  @Get(':id')
  @Roles('ADMIN', 'OPERATOR')
  detail(@Param('id', ParseUUIDPipe) id: string, @CurrentUser() user: AuthUser, @Ip() ip: string) {
    return this.violations.detail(id, user, ip ?? null);
  }

  @Patch(':id/review')
  @Roles('ADMIN', 'OPERATOR') // decision 80
  review(@Param('id', ParseUUIDPipe) id: string, @Body() dto: ReviewDto, @CurrentUser() user: AuthUser, @Ip() ip: string) {
    return this.violations.review(id, dto, user, ip ?? null);
  }

  @Delete(':id')
  @Roles('ADMIN')
  remove(@Param('id', ParseUUIDPipe) id: string, @Body() dto: DeleteViolationDto, @CurrentUser() user: AuthUser, @Ip() ip: string) {
    return this.violations.softDelete(id, dto, user, ip ?? null);
  }
}
