import { EnvError, readEnv } from './env.js';

const BASE = {
  DATABASE_URL: 'postgresql://app:app@localhost:5432/traffic',
  JWT_SECRET: 's',
  JWT_EXPIRES_IN: '8h',
  CORS_ORIGIN: 'http://localhost:5173',
};

describe('readEnv', () => {
  it('reads the 18.4 variables with PORT defaulting to 3000', () => {
    expect(readEnv(BASE)).toEqual({
      databaseUrl: BASE.DATABASE_URL, jwtSecret: 's', jwtExpiresIn: '8h', corsOrigin: BASE.CORS_ORIGIN, port: 3000,
    });
    expect(readEnv({ ...BASE, PORT: '4000' }).port).toBe(4000);
  });

  it('names every missing variable', () => {
    expect(() => readEnv({ ...BASE, JWT_SECRET: '', CORS_ORIGIN: undefined })).toThrow(/JWT_SECRET, CORS_ORIGIN/);
  });

  it('rejects a malformed expiry or port', () => {
    expect(() => readEnv({ ...BASE, JWT_EXPIRES_IN: 'eight hours' })).toThrow(EnvError);
    expect(() => readEnv({ ...BASE, PORT: '70000' })).toThrow(EnvError);
    expect(readEnv({ ...BASE, JWT_EXPIRES_IN: '3600' }).jwtExpiresIn).toBe('3600');
  });
});
