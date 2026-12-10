-- Least privilege (PROJE.md 9.5, decision 52). The migration user owns the tables; the API
-- connects as a separate login that is a member of app_runtime (prisma/create-app-user.ts).
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
    CREATE ROLE app_runtime NOLOGIN;
  END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO app_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_runtime;

-- Migration history is not the application's business.
REVOKE ALL ON "_prisma_migrations" FROM app_runtime;

-- Audit log: append and read only. No UPDATE, DELETE or TRUNCATE for the application.
REVOKE ALL ON "audit_logs" FROM app_runtime;
GRANT SELECT, INSERT ON "audit_logs" TO app_runtime;

-- Tables created by later migrations (run by this owner) get the same DML rights.
-- A new table that must be append-only needs its own REVOKE in its migration.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO app_runtime;
