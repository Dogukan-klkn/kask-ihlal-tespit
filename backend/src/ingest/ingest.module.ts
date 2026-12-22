import { Module } from '@nestjs/common';
import { MulterModule } from '@nestjs/platform-express';
import { memoryStorage } from 'multer';
import { AuditModule } from '../audit/audit.module.js';
import { CamerasModule } from '../cameras/cameras.module.js';
import { ENV, type Env } from '../config/env.js';
import { DemoModule } from '../demo/demo.module.js';
import { FILE_RULES } from './evidence-files.js';
import { IngestController } from './ingest.controller.js';
import { IngestService } from './ingest.service.js';

@Module({
  imports: [
    AuditModule,
    CamerasModule,
    DemoModule,
    MulterModule.registerAsync({
      inject: [ENV],
      useFactory: (env: Env) => ({
        // In memory only: files are checked before anything touches the disk. The global cap is
        // the largest per-type limit; checkEvidence() enforces the per-type limits (decision 48).
        storage: memoryStorage(),
        limits: {
          fileSize: Math.max(env.ingestMaxImageBytes, env.ingestMaxClipBytes),
          fieldSize: env.ingestMaxManifestBytes,
          files: FILE_RULES.length,
          fields: 1,
          parts: FILE_RULES.length + 1,
        },
      }),
    }),
  ],
  controllers: [IngestController],
  providers: [IngestService],
})
export class IngestModule {}
