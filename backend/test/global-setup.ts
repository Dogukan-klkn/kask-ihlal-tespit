import { execSync } from 'node:child_process';
import pg from 'pg';
import { ensureAppUser } from '../prisma/app-user.js';
import { testDatabaseUrl, testOwnerUrl } from './test-db.js';

export default async function setup(): Promise<void> {
  const owner = new URL(testOwnerUrl());
  const name = owner.pathname.slice(1);
  if (!name.endsWith('_test')) throw new Error(`refusing to recreate non-test database "${name}"`);
  const admin = new URL(owner);
  admin.pathname = '/postgres';
  const client = new pg.Client({ connectionString: admin.toString() });
  await client.connect();
  try {
    await client.query(`DROP DATABASE IF EXISTS "${name}" WITH (FORCE)`);
    await client.query(`CREATE DATABASE "${name}"`);
  } finally {
    await client.end();
  }
  execSync('npx prisma migrate deploy', { env: { ...process.env, MIGRATION_DATABASE_URL: owner.toString() }, stdio: 'pipe' });
  // The app login is cluster-wide; this grants it CONNECT on the test database too.
  await ensureAppUser(owner.toString(), testDatabaseUrl());
}
