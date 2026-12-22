import { INestApplication, Module, ValidationPipe } from '@nestjs/common';
import { ScheduleModule } from '@nestjs/schedule';
import { IoAdapter } from '@nestjs/platform-socket.io';
import type { ServerOptions } from 'socket.io';
import { AuditModule } from './audit/audit.module.js';
import { AuthModule } from './auth/auth.module.js';
import { CamerasModule } from './cameras/cameras.module.js';
import type { Env } from './config/env.js';
import { DemoModule } from './demo/demo.module.js';
import { EvidenceModule } from './evidence/evidence.module.js';
import { IngestModule } from './ingest/ingest.module.js';
import { PrismaModule } from './prisma/prisma.module.js';
import { RealtimeModule } from './realtime/realtime.module.js';
import { RetentionModule } from './retention/retention.module.js';
import { SearchModule } from './search/search.module.js';
import { StatsModule } from './stats/stats.module.js';
import { StorageModule } from './storage/storage.module.js';
import { UsersModule } from './users/users.module.js';
import { ViolationsModule } from './violations/violations.module.js';

// No static file serving anywhere in the app: evidence leaves only through /evidence/:fileId (decision 50).
@Module({
  imports: [
    ScheduleModule.forRoot(),
    PrismaModule, StorageModule, RealtimeModule, AuditModule, AuthModule, UsersModule, CamerasModule,
    DemoModule, IngestModule, ViolationsModule, EvidenceModule, SearchModule, StatsModule, RetentionModule,
  ],
})
export class AppModule {}

export const API_PREFIX = 'api/v1';

/** Socket.IO with the same CORS origins as the REST API. */
class CorsIoAdapter extends IoAdapter {
  constructor(
    app: INestApplication,
    private readonly origins: string[],
  ) {
    super(app);
  }

  override createIOServer(port: number, options?: ServerOptions) {
    return super.createIOServer(port, { ...options, cors: { origin: this.origins, credentials: true } } as ServerOptions);
  }
}

/** Global HTTP setup shared by main.ts and the e2e tests. */
export function configureApp(app: INestApplication, env: Env): INestApplication {
  const origins = env.corsOrigin.split(',').map((o) => o.trim());
  app.setGlobalPrefix(API_PREFIX);
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true, transform: true }));
  app.enableCors({ origin: origins, credentials: true });
  app.useWebSocketAdapter(new CorsIoAdapter(app, origins));
  return app;
}
