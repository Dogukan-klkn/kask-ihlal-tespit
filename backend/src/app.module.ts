import { INestApplication, Module, ValidationPipe } from '@nestjs/common';
import { AuditModule } from './audit/audit.module.js';
import { AuthModule } from './auth/auth.module.js';
import { CamerasModule } from './cameras/cameras.module.js';
import type { Env } from './config/env.js';
import { PrismaModule } from './prisma/prisma.module.js';
import { UsersModule } from './users/users.module.js';

@Module({
  imports: [PrismaModule, AuditModule, AuthModule, UsersModule, CamerasModule],
})
export class AppModule {}

export const API_PREFIX = 'api/v1';

/** Global HTTP setup shared by main.ts and the e2e tests. */
export function configureApp(app: INestApplication, env: Env): INestApplication {
  app.setGlobalPrefix(API_PREFIX);
  app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true, transform: true }));
  app.enableCors({ origin: env.corsOrigin.split(',').map((o) => o.trim()), credentials: true });
  return app;
}
