-- SARJAN 2.0 · Phase 9 · Least-privilege runtime database role for the Core API.
--
-- Why: the postgis container's POSTGRES_USER owns the schema and is a PostgreSQL SUPERUSER. Used at runtime it
-- could disable the append-only audit triggers (ALTER TABLE ... DISABLE TRIGGER, SET session_replication_role),
-- drop tables or read any database. This script creates "sarjan_runtime", which the API uses for normal requests:
--   * parcels, assessments, officer_decisions: SELECT, INSERT   (rows are never changed or removed by the API)
--   * loan_applications:                       SELECT, INSERT, UPDATE (status ASSESSED -> DECISION_RECORDED)
--   * audit_events:                            SELECT, INSERT only (triggers also block UPDATE/DELETE/TRUNCATE)
--   * no DELETE, TRUNCATE, DDL, ownership, trigger control, sequences or Flyway history; not superuser,
--     no CREATEDB / CREATEROLE / REPLICATION / BYPASSRLS. Identity columns need no sequence grant.
-- Flyway keeps migrating with the owner account (SARJAN_DB_MIGRATION_USERNAME / _PASSWORD). If those are unset,
-- Flyway falls back to the runtime account and startup fails on flyway_schema_history: intended, not a bug.
--
-- Run AFTER Flyway has migrated, as the owner (idempotent; re-run after any migration that adds a table):
--   docker exec -i sarjan-postgis sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < services/core-api/src/main/resources/db/roles/least_privilege_runtime_role.sql
-- The role is created NOLOGIN. Set its password interactively (typed, never in files or shell history), then
-- enable login:
--   docker exec -it sarjan-postgis sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\password sarjan_runtime"'
--   docker exec sarjan-postgis sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "ALTER ROLE sarjan_runtime LOGIN"'
-- Then in services/core-api/.env (never committed):
--   SARJAN_DB_MIGRATION_USERNAME / SARJAN_DB_MIGRATION_PASSWORD = the owner account (Flyway; docker-compose)
--   SARJAN_DB_USERNAME / SARJAN_DB_PASSWORD                     = sarjan_runtime and its new password

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sarjan_runtime') THEN
        CREATE ROLE sarjan_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
    END IF;
END
$$;
-- re-asserted on every run; LOGIN and the password are left as the operator set them
ALTER ROLE sarjan_runtime NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT CONNECTION LIMIT 50;

-- database: only the runtime role (and the owner/superuser) may connect; nobody else may create temp tables
DO $$
BEGIN
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM sarjan_runtime', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO sarjan_runtime', current_database());
END
$$;

-- schema: use objects, never create them
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM sarjan_runtime;
GRANT USAGE ON SCHEMA public TO sarjan_runtime;

-- start from nothing so re-running also removes privileges granted by earlier versions of this script
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM sarjan_runtime;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM sarjan_runtime;

GRANT SELECT, INSERT         ON parcels, assessments, officer_decisions TO sarjan_runtime;
GRANT SELECT, INSERT, UPDATE ON loan_applications                       TO sarjan_runtime;
GRANT SELECT, INSERT         ON audit_events                            TO sarjan_runtime;
-- PostGIS reference data (normally also readable by PUBLIC)
GRANT SELECT ON spatial_ref_sys TO sarjan_runtime;
