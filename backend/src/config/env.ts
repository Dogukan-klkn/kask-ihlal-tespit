// Backend environment (PROJE.md 18.4). Read once at start-up; a missing or invalid value stops the
// process with a clear message instead of failing later at the first request. No defaults live in
// code: every threshold and limit comes from .env (NFR-09).
import { existsSync } from 'node:fs';

export type RetentionMode = 'purge_files' | 'anonymize' | 'delete';
export type StorageDriver = 'local' | 'minio';

export interface Env {
  databaseUrl: string;
  jwtSecret: string;
  jwtExpiresIn: string;
  corsOrigin: string;
  port: number;
  storageDriver: StorageDriver;
  storagePath: string;
  retentionDays: number;
  retentionMode: RetentionMode;
  retentionCron: string;
  loginRateLimitMax: number;
  loginRateLimitWindowSeconds: number;
  ingestMaxImageBytes: number;
  ingestMaxClipBytes: number;
  ingestMaxManifestBytes: number;
  cameraOfflineAfterSeconds: number;
  statsTimezone: string;
  /** "Canlı demoyu başlat" (decision 100). null = off (default): no demo routes, nothing changes. */
  demo: DemoEnv | null;
}

export interface DemoEnv {
  controlUrl: string; // the demo control service, 127.0.0.1 only
  controlSecret: string;
  runSeconds: number;
}

export class EnvError extends Error {}

/** Load backend/.env into process.env if present (values already set in the environment win). */
export function loadDotEnv(path = '.env'): void {
  if (existsSync(path)) process.loadEnvFile(path);
}

const DURATION = /^\d+\s*(ms|s|m|h|d|w|y)?$/;
const REQUIRED = [
  'DATABASE_URL', 'JWT_SECRET', 'JWT_EXPIRES_IN', 'CORS_ORIGIN', 'STORAGE_DRIVER', 'STORAGE_PATH',
  'RETENTION_DAYS', 'RETENTION_MODE', 'RETENTION_CRON', 'LOGIN_RATE_LIMIT_MAX', 'LOGIN_RATE_LIMIT_WINDOW_SECONDS',
  'INGEST_MAX_IMAGE_BYTES', 'INGEST_MAX_CLIP_BYTES', 'INGEST_MAX_MANIFEST_BYTES', 'CAMERA_OFFLINE_AFTER_SECONDS',
  'STATS_TIMEZONE',
] as const;

function positiveInt(source: NodeJS.ProcessEnv, key: string): number {
  const raw = source[key]!.trim();
  const n = Number(raw);
  if (!/^\d+$/.test(raw) || !Number.isSafeInteger(n) || n <= 0) throw new EnvError(`${key} must be a positive integer (got "${raw}")`);
  return n;
}

function oneOf<T extends string>(source: NodeJS.ProcessEnv, key: string, values: readonly T[]): T {
  const v = source[key]!.trim() as T;
  if (!values.includes(v)) throw new EnvError(`${key} must be one of ${values.join(' | ')} (got "${v}")`);
  return v;
}

export function readEnv(source: NodeJS.ProcessEnv = process.env): Env {
  const missing = REQUIRED.filter((k) => !source[k] || !source[k]!.trim());
  if (missing.length) throw new EnvError(`missing environment variable(s): ${missing.join(', ')}`);

  const jwtExpiresIn = source.JWT_EXPIRES_IN!.trim();
  if (!DURATION.test(jwtExpiresIn)) {
    throw new EnvError(`JWT_EXPIRES_IN must look like 8h, 30m or 3600 (got "${jwtExpiresIn}")`);
  }
  const port = Number(source.PORT ?? 3000);
  if (!Number.isInteger(port) || port <= 0 || port > 65535) throw new EnvError(`invalid PORT: ${source.PORT}`);

  const statsTimezone = source.STATS_TIMEZONE!.trim();
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: statsTimezone });
  } catch {
    throw new EnvError(`STATS_TIMEZONE is not a valid IANA time zone: "${statsTimezone}"`);
  }
  const retentionCron = source.RETENTION_CRON!.trim();
  if (retentionCron.split(/\s+/).length < 5) throw new EnvError(`RETENTION_CRON must be a cron expression (got "${retentionCron}")`);

  const storageDriver = oneOf(source, 'STORAGE_DRIVER', ['local', 'minio'] as const);
  if (storageDriver === 'minio') throw new EnvError('STORAGE_DRIVER=minio is not implemented yet (PROJE.md 4: optional); use local');

  return {
    demo: readDemo(source),
    databaseUrl: source.DATABASE_URL!,
    jwtSecret: source.JWT_SECRET!,
    jwtExpiresIn,
    corsOrigin: source.CORS_ORIGIN!,
    port,
    storageDriver,
    storagePath: source.STORAGE_PATH!.trim(),
    retentionDays: positiveInt(source, 'RETENTION_DAYS'),
    retentionMode: oneOf(source, 'RETENTION_MODE', ['purge_files', 'anonymize', 'delete'] as const),
    retentionCron,
    loginRateLimitMax: positiveInt(source, 'LOGIN_RATE_LIMIT_MAX'),
    loginRateLimitWindowSeconds: positiveInt(source, 'LOGIN_RATE_LIMIT_WINDOW_SECONDS'),
    ingestMaxImageBytes: positiveInt(source, 'INGEST_MAX_IMAGE_BYTES'),
    ingestMaxClipBytes: positiveInt(source, 'INGEST_MAX_CLIP_BYTES'),
    ingestMaxManifestBytes: positiveInt(source, 'INGEST_MAX_MANIFEST_BYTES'),
    cameraOfflineAfterSeconds: positiveInt(source, 'CAMERA_OFFLINE_AFTER_SECONDS'),
    statsTimezone,
  };
}

/** DEMO_MODE is off unless it is exactly "true"; then the other DEMO_* values are required. */
function readDemo(source: NodeJS.ProcessEnv): DemoEnv | null {
  const mode = (source.DEMO_MODE ?? '').trim().toLowerCase();
  if (mode === '' || mode === 'false') return null;
  if (mode !== 'true') throw new EnvError(`DEMO_MODE must be true or false (got "${source.DEMO_MODE}")`);
  const missing = ['DEMO_CONTROL_URL', 'DEMO_CONTROL_SECRET', 'DEMO_RUN_SECONDS'].filter((k) => !source[k]?.trim());
  if (missing.length) throw new EnvError(`DEMO_MODE=true needs: ${missing.join(', ')}`);
  const controlUrl = source.DEMO_CONTROL_URL!.trim();
  let host: string;
  try {
    host = new URL(controlUrl).hostname;
  } catch {
    throw new EnvError(`DEMO_CONTROL_URL is not a URL: "${controlUrl}"`);
  }
  if (host !== '127.0.0.1' && host !== 'localhost') throw new EnvError('DEMO_CONTROL_URL must point to 127.0.0.1 (the demo control service is local only)');
  return { controlUrl: controlUrl.replace(/\/+$/, ''), controlSecret: source.DEMO_CONTROL_SECRET!.trim(), runSeconds: positiveInt(source, 'DEMO_RUN_SECONDS') };
}

export const ENV = Symbol('ENV');
