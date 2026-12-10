import { Global, Module } from '@nestjs/common';
import { ENV, type Env } from '../config/env.js';
import { EvidenceStorage, LocalEvidenceStorage } from './storage.js';

@Global()
@Module({
  providers: [
    {
      provide: EvidenceStorage,
      inject: [ENV],
      // readEnv() already refuses STORAGE_DRIVER=minio (interface only for now).
      useFactory: (env: Env) => new LocalEvidenceStorage(env.storagePath),
    },
  ],
  exports: [EvidenceStorage],
})
export class StorageModule {}
