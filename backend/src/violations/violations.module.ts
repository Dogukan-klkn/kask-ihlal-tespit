import { Module } from '@nestjs/common';
import { AuditModule } from '../audit/audit.module.js';
import { ViolationsController } from './violations.controller.js';
import { ViolationsService } from './violations.service.js';

@Module({
  imports: [AuditModule],
  controllers: [ViolationsController],
  providers: [ViolationsService],
})
export class ViolationsModule {}
