import { createHash, randomBytes } from 'node:crypto';

// Camera API keys are 256-bit random secrets. Only their SHA-256 is stored: unlike passwords they
// carry full entropy, so a fast hash is safe and allows an indexed lookup on every edge request.
const KEY_PREFIX = 'ck_';

export function generateApiKey(): string {
  return KEY_PREFIX + randomBytes(32).toString('base64url');
}

export function hashApiKey(key: string): string {
  return createHash('sha256').update(key, 'utf8').digest('hex');
}

export function looksLikeApiKey(value: unknown): value is string {
  return typeof value === 'string' && value.startsWith(KEY_PREFIX) && value.length >= KEY_PREFIX.length + 43 && value.length <= 128;
}
