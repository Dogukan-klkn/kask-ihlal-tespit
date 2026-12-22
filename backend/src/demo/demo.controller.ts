import { Controller, Get, HttpCode, Ip, Post } from '@nestjs/common';
import { CurrentUser, Roles, type AuthUser } from '../auth/decorators.js';
import { DemoService } from './demo.service.js';

/** Live demo (decision 100). With DEMO_MODE off DemoGateMiddleware answers 404 before any guard. */
@Controller('demo')
export class DemoController {
  constructor(private readonly demo: DemoService) {}

  /** Status for the Live Monitor; Operators see it too (no button). */
  @Get('status')
  @Roles('ADMIN', 'OPERATOR')
  status() {
    return this.demo.status();
  }

  /** "Canlı demoyu başlat": start, or restart while running. Admin only. */
  @Post('start')
  @HttpCode(200)
  @Roles('ADMIN')
  start(@CurrentUser() user: AuthUser, @Ip() ip: string) {
    return this.demo.start(user, ip ?? null);
  }
}
