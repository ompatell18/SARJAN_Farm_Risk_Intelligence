# 06 · Secure local development setup

All commands run in `services/core-api` (PowerShell). Docker Desktop must be running.

## 1. Configure `.env` (never commit it)

```powershell
Copy-Item .env.example .env   # only if you do not have one yet
```

Replace every `change-me-local-only` with your own value. Dev-user passwords need **at least 12 characters,
not the username**. To generate a value:

```powershell
-join ((48..57)+(97..102) | Get-Random -Count 24 | ForEach-Object {[char]$_})
```

Keys added in Phase 7: `KSHETRAPAL_KC_PORT`, `KSHETRAPAL_KC_ADMIN_USERNAME`, `KSHETRAPAL_KC_ADMIN_PASSWORD`,
`KSHETRAPAL_KC_BACKEND_CLIENT_SECRET`, `KSHETRAPAL_DEV_{ADMIN,OFFICER,MANAGER,ANALYST}_PASSWORD`,
`KSHETRAPAL_SECURITY_ISSUER_URI`, `KSHETRAPAL_SECURITY_AUDIENCE`, `KSHETRAPAL_CORS_ALLOWED_ORIGINS` (and optionally
`KSHETRAPAL_SECURITY_JWK_SET_URI`, `KSHETRAPAL_SECURITY_CLOCK_SKEW`). Compose refuses to start Keycloak if a secret is
missing (`${VAR:?}`). `.env` is git-ignored.

## 2. Start PostGIS and Keycloak

```powershell
docker compose up -d
```

```powershell
docker compose ps
```

Wait until `kshetrapal-keycloak` is `healthy` (about 30–60 s on first start, while the realm imports). Both
services bind to **127.0.0.1 only**.

## 3. Admin console (local access)

* URL: `http://localhost:8180/admin/` (or `http://localhost:<KSHETRAPAL_KC_PORT>/admin/`)
* Bootstrap admin: `KSHETRAPAL_KC_ADMIN_USERNAME` / `KSHETRAPAL_KC_ADMIN_PASSWORD` from `.env` (master realm)
* Kshetrapal user admin: `http://localhost:8180/admin/kshetrapal/console/` as `dev-admin`

## 4. Run the engine and the Core API

Load `.env` into the shell (the snippet in [../05-backend/05_environment_and_local_setup.md](../05-backend/05_environment_and_local_setup.md)),
start the Python engine on 127.0.0.1:8000, then:

```powershell
mvn spring-boot:run
```

The Core API refuses to start without `KSHETRAPAL_SECURITY_ISSUER_URI`. It needs Keycloak only when the first
token arrives (to fetch keys).

## 5. Tests

```powershell
mvn test
```

The suite needs Docker. It starts its own PostGIS and its own Keycloak with random passwords and touches none
of your containers. The Keycloak image is `keycloak.image` in `pom.xml`, the same as compose.

## Good practice

* Treat the dev passwords as local only; never reuse real passwords.
* `kshetrapal-dev-cli` (password grant) exists for local testing only.
* Keep `SERVER_ADDRESS=127.0.0.1` and both containers on loopback.
* Reset local identities: `docker compose down`, then `docker volume rm core-api_kshetrapal-kcdata` (deletes
  Keycloak users and sessions only; the PostGIS volume is separate).
