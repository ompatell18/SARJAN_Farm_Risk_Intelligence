# Flyway migrations

* Location: `services/core-api/src/main/resources/db/migration/`
* Current: `V1__baseline_schema.sql` (PostGIS extension, 5 tables, constraints, indexes, audit triggers).
* Flyway 12 (Spring Boot managed) with `flyway-database-postgresql`; it runs automatically at application
  start and records history in `flyway_schema_history`. Hibernate never changes the schema
  (`spring.jpa.hibernate.ddl-auto=none`).

## Rules for new migrations

1. Never edit an applied migration; Flyway validates checksums and refuses to start if one changed.
2. Add `V2__short_description.sql`, `V3__…` in order. One logical change per file.
3. Keep every rule that protects decision-support integrity (score only when completed, no automatic
   decision states, append-only audit) unless the change is explicitly approved and documented.
4. Every geometry column stays SRID 4326 unless a CRS decision is documented.
5. Test new migrations with `mvn test`: the integration tests apply all migrations to a fresh
   PostGIS container.

## Running

* Automatically: start the application (`mvn spring-boot:run`), Flyway migrates first.
* The PostGIS extension: `CREATE EXTENSION IF NOT EXISTS postgis` is in V1. The database user therefore
  needs permission to create the extension on first run (the docker-compose user owns the database, so it
  can). In a managed environment, have a DBA create the extension beforehand; the statement is then a no-op.
* Inspect: `SELECT version, description, success FROM flyway_schema_history;`

## Production note

A production deployment should run migrations with a separate migration role and run the application
with a role that has only DML rights (and no UPDATE/DELETE/TRUNCATE on `audit_events`). Phase 6 uses one
role for local development only.

## V2__authenticated_identity.sql (Phase 7)

Adds authenticated identity without touching existing rows:

* `officer_decisions`: `officer_username`, `officer_roles` (nullable), CHECK `ck_officer_decisions_verified_identity`
  (a verified decision must record roles).
* `audit_events`: `actor_roles`, `outcome` (nullable; CHECK `ck_audit_events_outcome` ∈ SUCCESS/FAILURE/DENIED),
  CHECK `ck_audit_events_verified_actor` (verified events need roles and outcome), event type `ACCESS_DENIED`
  added to `ck_audit_events_type`.
* Indexes `ix_audit_events_occurred`, `ix_audit_events_actor`, `ix_officer_decisions_decided` for the new
  review and audit listings.

Nullable `ADD COLUMN` rewrites no rows and fires no UPDATE trigger, so Phase 6 rows (actor `unauthenticated`,
unverified) stay exactly as written. `IdentityMigrationIT` verifies this on a V1 database with data.
