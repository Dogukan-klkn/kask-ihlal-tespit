import { ExecutionContext, UnauthorizedException } from '@nestjs/common';
import type { PrismaService } from '../prisma/prisma.service.js';
import { generateApiKey, hashApiKey, looksLikeApiKey } from './api-key.js';
import { CameraKeyGuard } from './camera-key.guard.js';

describe('camera API keys', () => {
  it('are random, prefixed and hashed with SHA-256', () => {
    const a = generateApiKey();
    const b = generateApiKey();
    expect(a).not.toEqual(b);
    expect(looksLikeApiKey(a)).toBe(true);
    expect(hashApiKey(a)).toMatch(/^[0-9a-f]{64}$/);
    expect(hashApiKey(a)).toEqual(hashApiKey(a));
    expect(hashApiKey(a)).not.toEqual(hashApiKey(b));
  });

  it('reject malformed values', () => {
    for (const v of [undefined, '', 'abc', 'ck_short', 42, ['ck_x'], `ck_${'a'.repeat(200)}`]) {
      expect(looksLikeApiKey(v)).toBe(false);
    }
  });
});

describe('CameraKeyGuard', () => {
  const key = generateApiKey();
  const camera = { id: 'CAM-01', name: 'Ana Yol', plateFormat: 'TR' };

  function run(header: unknown) {
    const findUnique = vi.fn(async ({ where }: { where: { apiKeyHash: string } }) =>
      where.apiKeyHash === hashApiKey(key) ? camera : null,
    );
    const guard = new CameraKeyGuard({ camera: { findUnique } } as unknown as PrismaService);
    const req: Record<string, unknown> = { headers: header === undefined ? {} : { 'x-camera-key': header } };
    const c = { switchToHttp: () => ({ getRequest: () => req }) } as unknown as ExecutionContext;
    return { result: guard.canActivate(c), req, findUnique };
  }

  it('accepts the right key and attaches the camera', async () => {
    const { result, req, findUnique } = run(key);
    await expect(result).resolves.toBe(true);
    expect(req.camera).toEqual(camera);
    // Only the hash ever reaches the database.
    expect(findUnique.mock.calls[0][0]).toEqual({ where: { apiKeyHash: hashApiKey(key) }, select: { id: true, name: true, plateFormat: true } });
  });

  it('missing, malformed or unknown keys -> 401', async () => {
    await expect(run(undefined).result).rejects.toThrow(UnauthorizedException);
    await expect(run('not-a-key').result).rejects.toThrow(UnauthorizedException);
    await expect(run(generateApiKey()).result).rejects.toThrow(UnauthorizedException);
  });
});
