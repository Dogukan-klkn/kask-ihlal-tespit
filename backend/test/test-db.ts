import { loadDotEnv } from '../src/config/env.js';

/** DATABASE_URL of backend/.env with the database name replaced by <name>_test. */
export function testDatabaseUrl(): string {
  loadDotEnv();
  if (process.env.TEST_DATABASE_URL) return process.env.TEST_DATABASE_URL;
  if (!process.env.DATABASE_URL) throw new Error('DATABASE_URL is not set (copy backend/.env.example to backend/.env)');
  const url = new URL(process.env.DATABASE_URL);
  const name = url.pathname.replace(/^\//, '');
  // Idempotent: a second test file in the same process already sees the _test URL.
  url.pathname = name.endsWith('_test') ? name : `${name}_test`;
  return url.toString();
}
