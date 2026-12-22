import { Inject, Injectable, MiddlewareConsumer, Module, NestMiddleware, NestModule, NotFoundException } from '@nestjs/common';
import { AuditModule } from '../audit/audit.module.js';
import { ENV, type Env } from '../config/env.js';
import { DemoControlClient } from './demo-control.client.js';
import { DemoController } from './demo.controller.js';
import { DemoService } from './demo.service.js';

/** DEMO_MODE off: the demo routes do not exist (404), checked before the JWT and role guards. */
@Injectable()
export class DemoGateMiddleware implements NestMiddleware {
  constructor(@Inject(ENV) private readonly env: Env) {}

  use(_req: unknown, _res: unknown, next: (e?: unknown) => void): void {
    if (!this.env.demo) return next(new NotFoundException());
    next();
  }
}

@Module({
  imports: [AuditModule],
  controllers: [DemoController],
  providers: [DemoService, DemoControlClient, DemoGateMiddleware],
  exports: [DemoService],
})
export class DemoModule implements NestModule {
  configure(consumer: MiddlewareConsumer): void {
    consumer.apply(DemoGateMiddleware).forRoutes(DemoController);
  }
}
