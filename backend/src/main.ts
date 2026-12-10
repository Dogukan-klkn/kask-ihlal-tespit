import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { AppModule, configureApp } from './app.module.js';
import { EnvError, loadDotEnv, readEnv } from './config/env.js';

async function bootstrap(): Promise<void> {
  loadDotEnv();
  let env;
  try {
    env = readEnv();
  } catch (e) {
    if (e instanceof EnvError) {
      console.error(`configuration error: ${e.message} (see backend/.env.example)`);
      process.exit(1);
    }
    throw e;
  }
  const app = configureApp(await NestFactory.create(AppModule), env);
  await app.listen(env.port);
}

await bootstrap();
