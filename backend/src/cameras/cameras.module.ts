import { Module } from '@nestjs/common';
import { AuditModule } from '../audit/audit.module.js';
import { CameraKeyGuard } from './camera-key.guard.js';
import { CameraStatusService } from './camera-status.service.js';
import { CamerasController } from './cameras.controller.js';
import { CamerasService } from './cameras.service.js';

@Module({
  imports: [AuditModule],
  controllers: [CamerasController],
  providers: [CamerasService, CameraKeyGuard, CameraStatusService],
  exports: [CameraKeyGuard, CameraStatusService],
})
export class CamerasModule {}
