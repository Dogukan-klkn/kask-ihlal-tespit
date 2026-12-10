// npm run db:app-user (also part of npm run db:migrate).
import { loadDotEnv } from '../src/config/env.js';
import { ensureAppUser } from './app-user.js';

loadDotEnv();
const { MIGRATION_DATABASE_URL, DATABASE_URL } = process.env;
if (!MIGRATION_DATABASE_URL || !DATABASE_URL) {
  console.error('db:app-user: MIGRATION_DATABASE_URL and DATABASE_URL are required (see backend/.env.example)');
  process.exit(1);
}
try {
  const user = await ensureAppUser(MIGRATION_DATABASE_URL, DATABASE_URL);
  console.log(`db:app-user: login "${user}" is ready (member of app_runtime)`);
} catch (e) {
  console.error(`db:app-user: ${(e as Error).message}`);
  process.exit(1);
}
