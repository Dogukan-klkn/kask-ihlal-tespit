import { Global, Module } from '@nestjs/common';
import { ENV, readEnv } from '../config/env.js';
import { PrismaService } from './prisma.service.js';

@Global()
@Module({
  providers: [{ provide: ENV, useFactory: () => readEnv() }, PrismaService],
  exports: [ENV, PrismaService],
})
export class PrismaModule {}
