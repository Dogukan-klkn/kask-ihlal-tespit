import { EnvError, readEnv } from './env.js';

export const ENV_BASE = {
  DATABASE_URL: 'postgresql://app:app@localhost:5432/traffic',
  JWT_SECRET: 's',
  JWT_EXPIRES_IN: '8h',
  CORS_ORIGIN: 'http://localhost:5173',
  STORAGE_DRIVER: 'local',
  STORAGE_PATH: './storage/evidence',
  RETENTION_DAYS: '30',
  RETENTION_MODE: 'purge_files',
  RETENTION_CRON: '0 3 * * *',
  LOGIN_RATE_LIMIT_MAX: '10',
  LOGIN_RATE_LIMIT_WINDOW_SECONDS: '60',
  INGEST_MAX_IMAGE_BYTES: '5242880',
  INGEST_MAX_CLIP_BYTES: '26214400',
  INGEST_MAX_MANIFEST_BYTES: '262144',
  CAMERA_OFFLINE_AFTER_SECONDS: '30',
  STATS_TIMEZONE: 'Europe/Istanbul',
};

describe('readEnv', () => {
  it('reads the 18.4 variables with PORT defaulting to 3000', () => {
    expect(readEnv(ENV_BASE)).toEqual({
      databaseUrl: ENV_BASE.DATABASE_URL, jwtSecret: 's', jwtExpiresIn: '8h', corsOrigin: ENV_BASE.CORS_ORIGIN, port: 3000,
      storageDriver: 'local', storagePath: './storage/evidence', retentionDays: 30, retentionMode: 'purge_files',
      retentionCron: '0 3 * * *', loginRateLimitMax: 10, loginRateLimitWindowSeconds: 60, ingestMaxImageBytes: 5242880,
      ingestMaxClipBytes: 26214400, ingestMaxManifestBytes: 262144, cameraOfflineAfterSeconds: 30, statsTimezone: 'Europe/Istanbul', demo: null,
    });
    expect(readEnv({ ...ENV_BASE, PORT: '4000' }).port).toBe(4000);
  });

  it('names every missing variable (no silent defaults in code)', () => {
    expect(() => readEnv({ ...ENV_BASE, JWT_SECRET: '', LOGIN_RATE_LIMIT_MAX: undefined })).toThrow(/JWT_SECRET, LOGIN_RATE_LIMIT_MAX/);
  });

  it.each([
    ['JWT_EXPIRES_IN', 'eight hours'],
    ['PORT', '70000'],
    ['RETENTION_MODE', 'shred'],
    ['RETENTION_DAYS', '0'],
    ['LOGIN_RATE_LIMIT_MAX', '1.5'],
    ['INGEST_MAX_CLIP_BYTES', '-1'],
    ['STATS_TIMEZONE', 'Mars/Olympus'],
    ['RETENTION_CRON', 'nightly'],
    ['STORAGE_DRIVER', 'ftp'],
  ])('rejects invalid %s=%s', (key, value) => {
    expect(() => readEnv({ ...ENV_BASE, [key]: value })).toThrow(EnvError);
  });

  it('DEMO_MODE is off by default and needs the control values when on (decision 100)', () => {
    expect(readEnv({ ...ENV_BASE, DEMO_MODE: 'false' }).demo).toBeNull();
    const on = { ...ENV_BASE, DEMO_MODE: 'true', DEMO_CONTROL_URL: 'http://127.0.0.1:8090/', DEMO_CONTROL_SECRET: 'x', DEMO_RUN_SECONDS: '60' };
    expect(readEnv(on).demo).toEqual({ controlUrl: 'http://127.0.0.1:8090', controlSecret: 'x', runSeconds: 60 });
    expect(() => readEnv({ ...on, DEMO_CONTROL_SECRET: '' })).toThrow(/DEMO_CONTROL_SECRET/);
    expect(() => readEnv({ ...on, DEMO_CONTROL_URL: 'http://10.0.0.5:8090' })).toThrow(/127.0.0.1/);
    expect(() => readEnv({ ...on, DEMO_MODE: 'yes' })).toThrow(EnvError);
  });

  it('refuses the minio driver until it is implemented', () => {
    expect(() => readEnv({ ...ENV_BASE, STORAGE_DRIVER: 'minio' })).toThrow(/not implemented/);
  });
});
