// Shared e2e setup: one Nest app on the test database with a throw-away evidence folder.
import type { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import { rmSync } from 'node:fs';
import { resolve } from 'node:path';
import { AppModule, configureApp } from '../src/app.module.js';
import { readEnv } from '../src/config/env.js';
import pg from 'pg';
import { testDatabaseUrl, testOwnerUrl } from './test-db.js';

/** Inside the project (git-ignored), never in the system temp folder. */
export const E2E_STORAGE = resolve('.test-tmp/e2e-evidence');

/**
 * Build the app. Env overrides are applied to process.env before the ENV provider reads it.
 * The login limit is raised by default so ordinary suites are not throttled; the rate-limit
 * suite passes its own low value.
 */
export async function createTestApp(overrides: Record<string, string> = {}): Promise<INestApplication> {
  const databaseUrl = testDatabaseUrl();
  Object.assign(process.env, { LOGIN_RATE_LIMIT_MAX: '10000', STORAGE_PATH: E2E_STORAGE, ...overrides, DATABASE_URL: databaseUrl });
  const moduleRef = await Test.createTestingModule({ imports: [AppModule] }).compile();
  const app = configureApp(moduleRef.createNestApplication(), readEnv());
  await app.init();
  return app;
}

/** Empty every table and the evidence folder so each e2e file starts clean. */
export async function resetState(_app?: INestApplication): Promise<void> {
  // The application login may not TRUNCATE (decision 52); resets run as the table owner.
  const client = new pg.Client({ connectionString: testOwnerUrl() });
  await client.connect();
  try {
    const { rows } = await client.query<{ tablename: string }>(
      `SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> '_prisma_migrations'`,
    );
    await client.query(`TRUNCATE ${rows.map((t) => `"${t.tablename}"`).join(', ')} RESTART IDENTITY CASCADE`);
  } finally {
    await client.end();
  }
  rmSync(E2E_STORAGE, { recursive: true, force: true });
}
