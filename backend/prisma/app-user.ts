// Creates or updates the API's database login (decision 52). Runs as the table owner
// (MIGRATION_DATABASE_URL); the login's name and password come from DATABASE_URL.
import pg from 'pg';

export async function ensureAppUser(ownerUrl: string, appUrl: string): Promise<string> {
  const app = new URL(appUrl);
  const owner = new URL(ownerUrl);
  const user = decodeURIComponent(app.username);
  const password = decodeURIComponent(app.password);
  const database = app.pathname.slice(1);
  if (!user || !password) throw new Error('DATABASE_URL must contain the application user name and password');
  if (user === decodeURIComponent(owner.username)) {
    throw new Error('DATABASE_URL must use a different user than MIGRATION_DATABASE_URL (least privilege)');
  }
  if (database !== owner.pathname.slice(1)) throw new Error('DATABASE_URL and MIGRATION_DATABASE_URL must point to the same database');

  const client = new pg.Client({ connectionString: ownerUrl });
  await client.connect();
  try {
    const exists = (await client.query('SELECT 1 FROM pg_roles WHERE rolname = $1', [user])).rowCount;
    const sql = exists
      ? "SELECT format('ALTER ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', $1::text, $2::text) AS q"
      : "SELECT format('CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', $1::text, $2::text) AS q";
    await client.query((await client.query<{ q: string }>(sql, [user, password])).rows[0].q);
    const grants = await client.query<{ q: string }>(
      "SELECT format('GRANT app_runtime TO %I', $1::text) AS q UNION ALL SELECT format('GRANT CONNECT ON DATABASE %I TO %I', $2::text, $1::text)",
      [user, database],
    );
    for (const { q } of grants.rows) await client.query(q);
  } finally {
    await client.end();
  }
  return user;
}
