import { loadDotEnv } from '../src/config/env.js';

/** The same URL with the database name replaced by <name>_test (idempotent). */
function toTest(raw: string | undefined, name: string): string {
  if (!raw) throw new Error(`${name} is not set (copy backend/.env.example to backend/.env)`);
  const url = new URL(raw);
  const db = url.pathname.replace(/^\//, '');
  url.pathname = db.endsWith('_test') ? db : `${db}_test`;
  return url.toString();
}

/** Least-privilege application login on the test database (what the API uses). */
export function testDatabaseUrl(): string {
  loadDotEnv();
  return toTest(process.env.DATABASE_URL, 'DATABASE_URL');
}

/** Table owner on the test database: migrations and resets only (decision 52). */
export function testOwnerUrl(): string {
  loadDotEnv();
  return toTest(process.env.MIGRATION_DATABASE_URL, 'MIGRATION_DATABASE_URL');
}
