// Decision 52: the API's database login cannot rewrite or wipe the audit log.
import pg from 'pg';
import { resetState } from './e2e-app.js';
import { testDatabaseUrl, testOwnerUrl } from './test-db.js';

let appDb: pg.Client;
let ownerDb: pg.Client;
const INSUFFICIENT_PRIVILEGE = '42501';

beforeAll(async () => {
  await resetState();
  appDb = new pg.Client({ connectionString: testDatabaseUrl() });
  ownerDb = new pg.Client({ connectionString: testOwnerUrl() });
  await appDb.connect();
  await ownerDb.connect();
});

afterAll(async () => {
  await appDb?.end();
  await ownerDb?.end();
});

async function denied(sql: string, params: unknown[] = []): Promise<string | undefined> {
  try {
    await appDb.query(sql, params);
  } catch (e) {
    return (e as { code?: string }).code;
  }
  return undefined;
}

describe('application database login (least privilege)', () => {
  it('is a separate, non-owner, non-superuser login', async () => {
    const { rows } = await appDb.query<{ me: string; su: boolean; owner: string }>(
      `SELECT current_user AS me, (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS su,
              (SELECT tableowner FROM pg_tables WHERE tablename = 'audit_logs') AS owner`,
    );
    expect(rows[0].su).toBe(false);
    expect(rows[0].me).not.toBe(rows[0].owner);
  });

  it('may INSERT and SELECT audit_logs', async () => {
    await appDb.query(`INSERT INTO audit_logs (action, actor_type) VALUES ('PRIVILEGE_TEST', 'SYSTEM')`);
    const { rows } = await appDb.query(`SELECT id FROM audit_logs WHERE action = 'PRIVILEGE_TEST'`);
    expect(rows).toHaveLength(1);
  });

  it.each([
    ['UPDATE', `UPDATE audit_logs SET action = 'X'`],
    ['DELETE', `DELETE FROM audit_logs`],
    ['TRUNCATE', `TRUNCATE audit_logs`],
    ['DROP', `DROP TABLE audit_logs`],
    ['ALTER (disable trigger)', `ALTER TABLE audit_logs DISABLE TRIGGER ALL`],
  ])('may not %s audit_logs', async (_name, sql) => {
    expect(await denied(sql)).toBe(INSUFFICIENT_PRIVILEGE);
    expect((await ownerDb.query(`SELECT count(*)::int AS n FROM audit_logs`)).rows[0].n).toBe(1);
  });

  it('may not TRUNCATE other tables, create tables or read migration history', async () => {
    expect(await denied(`TRUNCATE violations`)).toBe(INSUFFICIENT_PRIVILEGE);
    expect(await denied(`CREATE TABLE evil (id int)`)).toBe(INSUFFICIENT_PRIVILEGE);
    expect(await denied(`SELECT * FROM _prisma_migrations`)).toBe(INSUFFICIENT_PRIVILEGE);
  });

  it('keeps ordinary DML on the other tables', async () => {
    await appDb.query(`INSERT INTO cameras (id, name, api_key_hash) VALUES ('CAM-P', 'p', $1)`, ['a'.repeat(64)]);
    await appDb.query(`UPDATE cameras SET name = 'q' WHERE id = 'CAM-P'`);
    await appDb.query(`DELETE FROM cameras WHERE id = 'CAM-P'`);
  });

  it('the owner is still stopped by the append-only trigger (second line of defence)', async () => {
    await expect(ownerDb.query(`UPDATE audit_logs SET action = 'X'`)).rejects.toThrow(/append-only/);
  });
});
