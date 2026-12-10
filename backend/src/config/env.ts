// Backend environment (PROJE.md 18.4). Read once at start-up; a missing or invalid value stops the
// process with a clear message instead of failing later at the first request.
import { existsSync } from 'node:fs';

export interface Env {
  databaseUrl: string;
  jwtSecret: string;
  jwtExpiresIn: string;
  corsOrigin: string;
  port: number;
}

export class EnvError extends Error {}

/** Load backend/.env into process.env if present (values already set in the environment win). */
export function loadDotEnv(path = '.env'): void {
  if (existsSync(path)) process.loadEnvFile(path);
}

const DURATION = /^\d+\s*(ms|s|m|h|d|w|y)?$/;

export function readEnv(source: NodeJS.ProcessEnv = process.env): Env {
  const missing = ['DATABASE_URL', 'JWT_SECRET', 'JWT_EXPIRES_IN', 'CORS_ORIGIN'].filter(
    (k) => !source[k] || !source[k]!.trim(),
  );
  if (missing.length) throw new EnvError(`missing environment variable(s): ${missing.join(', ')}`);
  const jwtExpiresIn = source.JWT_EXPIRES_IN!.trim();
  if (!DURATION.test(jwtExpiresIn)) {
    throw new EnvError(`JWT_EXPIRES_IN must look like 8h, 30m or 3600 (got "${jwtExpiresIn}")`);
  }
  const port = Number(source.PORT ?? 3000);
  if (!Number.isInteger(port) || port <= 0 || port > 65535) throw new EnvError(`invalid PORT: ${source.PORT}`);
  return {
    databaseUrl: source.DATABASE_URL!,
    jwtSecret: source.JWT_SECRET!,
    jwtExpiresIn,
    corsOrigin: source.CORS_ORIGIN!,
    port,
  };
}

export const ENV = Symbol('ENV');
