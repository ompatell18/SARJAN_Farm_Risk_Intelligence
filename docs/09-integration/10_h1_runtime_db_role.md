# 10 · H1 closure: least-privilege runtime database account

**Status: closed and active since 2026-12-18.** The running Core API connects to PostgreSQL as
`kshetrapal_runtime`. Flyway migrations use the separate owner account.

## 1 · What changed

| File | Change |
|---|---|
| `services/core-api/src/main/resources/db/roles/least_privilege_runtime_role.sql` | Tightened. Gives `UPDATE` only on `loan_applications`, which is the only table whose rows the API changes (its status). Removes the grants on sequences (identity columns need none) and on `flyway_schema_history`. Revokes database `CONNECT`/`TEMP` from `PUBLIC` and grants `CONNECT` to the role. Every run starts by revoking all of the role's table and sequence privileges, so re-running it also removes extras left by older versions. Still idempotent. |
| `services/core-api/activate-runtime-role.ps1` (new) | Operator helper. Applies the script, reads a new password twice with hidden input, and hashes it locally into a SCRAM-SHA-256 verifier. Only that verifier reaches PostgreSQL, over stdin, so the password never appears in clear text on the server, in its logs or in the process list. Enables `LOGIN` and updates `.env` (see section 2). Never prints a value. |
| `services/core-api/src/main/resources/application.yml` | The Hikari pool sets `ApplicationName=kshetrapal-core-api`, so operators can see in `pg_stat_activity` which role the API uses. Comments on how Flyway and the runtime credentials are split. |
| `services/core-api/docker-compose.yml` | `POSTGRES_USER`/`POSTGRES_PASSWORD` now come from `KSHETRAPAL_DB_MIGRATION_*` (the owner), falling back to `KSHETRAPAL_DB_USERNAME/_PASSWORD`. The values resolve as before, so the container was not recreated. |
| `services/core-api/.env.example` | Separate migration (owner) and runtime account lines, placeholders only. |
| `PostgisTestBase.java` | Every integration test now migrates as the owner, applies the role script, and **runs the application as `kshetrapal_runtime`**. Test fixtures use a separate owner connection. |
| `LeastPrivilegeRoleIT.java` | 4 tests: <ul><li>the app connects as the role and Flyway history was written by the owner;</li><li>the script is idempotent and keeps login;</li><li>the privileges are exactly the minimum;</li><li>13 tampering and privilege-escalation attempts are refused.</li></ul> |
| `tools/phase9/live_verify.py` | New "Database role (H1)" section (19 checks). Every attempt runs under `SET LOCAL ROLE kshetrapal_runtime` inside a transaction that is rolled back. |

## 2 · Account separation

| Purpose | Account | Credentials in `.env` |
|---|---|---|
| API requests (Hikari pool) | `kshetrapal_runtime`: non-superuser, owns nothing, `CONNECTION LIMIT 50` | `KSHETRAPAL_DB_USERNAME` / `KSHETRAPAL_DB_PASSWORD` |
| Flyway migrations at startup; docker-compose `POSTGRES_USER`; operator tasks | `kshetrapal_app` (schema owner, container superuser) | `KSHETRAPAL_DB_MIGRATION_USERNAME` / `KSHETRAPAL_DB_MIGRATION_PASSWORD` |

If the migration variables are missing, Flyway falls back to the runtime account and startup **fails**, because
the runtime account cannot read `flyway_schema_history`. The API never silently runs on elevated rights.

## 3 · Effective privileges of `kshetrapal_runtime` (live, from `information_schema.role_table_grants`)

| Object | Privileges |
|---|---|
| `parcels`, `assessments`, `officer_decisions` | SELECT, INSERT |
| `loan_applications` | SELECT, INSERT, UPDATE |
| `audit_events` | SELECT, INSERT |
| `spatial_ref_sys` | SELECT |
| schema `public` | USAGE (no CREATE) |
| database `kshetrapal` | CONNECT (no CREATE, no TEMP) |
| sequences, `flyway_schema_history` | none |
| role attributes | LOGIN; not SUPERUSER, CREATEDB, CREATEROLE, REPLICATION or BYPASSRLS |

PostGIS functions (`ST_IsValid`, `ST_Area`, `ST_Centroid`) are executable by `PUBLIC` by default, so no
function grant is needed.

## 4 · Proof of the account the running API uses

`pg_stat_activity` was checked while the API was running (`application_name = 'kshetrapal-core-api'`):

| When | Sessions |
|---|---|
| Before the switch (2026-12-17) | `kshetrapal_app` × 10 (`PostgreSQL JDBC Driver`) |
| After the switch (2026-12-18) | **`kshetrapal_runtime` × 10**; owner JDBC sessions: 0 |

Two further proofs:
* **Flyway used the owner.** The API started, and Flyway validates `flyway_schema_history` at startup. The runtime
  role has no access to that table, so the validation must have run as the owner. `installed_by` contains only
  `kshetrapal_app`.
* **Automated.** `LeastPrivilegeRoleIT` asserts that `current_user` and `session_user` of the application's own
  `DataSource` equal `kshetrapal_runtime`.

## 5 · Audit tampering tests (live, as `kshetrapal_runtime`, rolled back)

| Attempt | Result |
|---|---|
| `UPDATE` / `DELETE` / `TRUNCATE audit_events` | `permission denied for table audit_events` |
| `ALTER TABLE audit_events DISABLE TRIGGER ALL` | `must be owner of table audit_events` |
| `DROP TRIGGER trg_audit_events_append_only` | `must be owner of relation audit_events` |
| `SET session_replication_role = replica` | `permission denied to set parameter` |
| `DELETE FROM parcels`, `UPDATE assessments` | `permission denied` |
| `CREATE TABLE` | `permission denied for schema public` |
| `ALTER ROLE kshetrapal_runtime SUPERUSER` | `permission denied to alter role` |
| Read and insert audit rows | allowed |
| Audit row count / max id before → after | 104:104 → 104:104 (unchanged) |
| Append-only triggers | both still enabled (`O`) |

The audit triggers still block UPDATE, DELETE and TRUNCATE for every account, the owner included. The role
removes the owner's ability to switch them off.

## 6 · Application workflow on the restricted account (live run 2026-12-18 04:23 UTC)

`tools/phase9/live_verify.py` with real Keycloak tokens for all four roles: **123/124 checks passed**. Evidence:
`evidence/live_verification_20261218T042310Z.json`.

**What passed:**
* Parcel registration and retrieval.
* Assessment creation (COMPLETED, PARTIALLY_AVAILABLE and rejected), retrieval and history filters.
* Idempotent replay, and 8 concurrent duplicates producing exactly one row.
* Decisions, overrides and the 409s.
* Credit Manager review.
* Audit insertion and the Admin audit viewer (16/16 denials audited).
* Rate limiting, and the full 44-cell role matrix.

**The one failure was a bug in the new check, not in the system.** The query that reads the trigger state
concatenated a `"char"` column without a cast, which PostgreSQL rejects, so the check saw no output. It was
fixed (`tgenabled::text`), and the section was re-run on its own: **19/19 passed**, with both triggers enabled.

The outage drills (`--outage`) were not repeated, because the database role does not change outage behaviour.

## 7 · Test results

| Suite | Result |
|---|---|
| Java, complete (`mvn test`, JDK 25, mirrored layout); all 42 integration tests run the app as `kshetrapal_runtime` | **210 / 210 passed** |
| PostgreSQL integration tests (Testcontainers PostGIS 18-3.6) | AssessmentApiIT 12, IdentityMigrationIT 2, KeycloakIT 4, LeastPrivilegeRoleIT 4, ParcelApiIT 4, RateLimitIT 1, SchemaConstraintsIT 5, SecurityAuditIT 10: all pass |
| SCRAM helper | Verifier tested against a throwaway PostgreSQL over a `scram-sha-256` path: correct password accepted, wrong password rejected |
| Live H1 section | 19 / 19 |
| Live workflow | 123 / 124 (the failure is explained in section 6) |

Python and the frontend were not re-run: no Python or frontend file changed. Their last results are 298/298 and
91/91.

## 8 · Remaining concerns

* **The migration account is still the container superuser.** It is used only at startup by Flyway and by
  operators. A dedicated non-superuser schema owner would also remove superuser rights from migrations. Note that
  `CREATE EXTENSION postgis` in V1 needs a superuser on a fresh database.
* **The owner and runtime credentials sit side by side in the same `.env`.** In production they belong in a
  secret store, and the migration credential should be given only to the migration job.
* **No TLS between the API and PostgreSQL.** Acceptable on loopback, not across a network.
* **The table `UPDATE` grant on `loan_applications` is table-wide.** It could be narrowed to the `status` and
  `updated_at` columns with a column-level grant.
* **After any future migration that adds a table, re-run the role script.** It deliberately grants nothing on
  future tables.
* **Rollback, if ever needed:** set `KSHETRAPAL_DB_USERNAME`/`_PASSWORD` in `.env` back to the `KSHETRAPAL_DB_MIGRATION_*`
  values and restart the API.
