# Environment variables and local setup

## Environment variables

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `KSHETRAPAL_DB_URL` | yes | — | JDBC URL, e.g. `jdbc:postgresql://localhost:5432/kshetrapal` |
| `KSHETRAPAL_DB_USERNAME` | yes | — | database user |
| `KSHETRAPAL_DB_PASSWORD` | yes | — | database password (never commit it) |
| `KSHETRAPAL_DB_POOL_SIZE` | no | 10 | Hikari pool size |
| `KSHETRAPAL_ENGINE_BASE_URL` | yes | — | Python engine, e.g. `http://localhost:8000` |
| `KSHETRAPAL_ENGINE_CONNECT_TIMEOUT` | no | `2s` | connect timeout |
| `KSHETRAPAL_ENGINE_READ_TIMEOUT` | no | `30s` | response timeout |
| `SERVER_ADDRESS` | no | `127.0.0.1` | bind address (loopback by default; no TLS locally) |
| `SERVER_PORT` | no | `8080` | HTTP port |
| `LOGGING_STRUCTURED_FORMAT_CONSOLE` | no | unset | `ecs` for JSON logs |
| `KSHETRAPAL_DB_NAME` | docker-compose only | `kshetrapal` | database created by the container |
| `KSHETRAPAL_DB_PORT` | docker-compose only | `5432` | host port published on 127.0.0.1 |

`services/core-api/.env.example` lists them. Copy it to `.env` (git-ignored) and set your own local
password. Docker Compose reads `.env`; Spring Boot does not, so export the variables in your shell.

## Prerequisites

* JDK 25 (`java -version`), Maven 3.9+
* Docker Desktop (for PostGIS and for the integration tests)
* Python 3.13 with the engine's virtual environment (`services/ai-geo-engine/.venv`)

## 1. Start PostgreSQL 18 + PostGIS

```powershell
cd services/core-api
Copy-Item .env.example .env      # then set KSHETRAPAL_DB_PASSWORD (and KSHETRAPAL_DB_PORT if 5432 is taken) BEFORE the first start
docker compose up -d
docker compose ps                # wait for "healthy"
```

The container listens on `127.0.0.1:5432` only, data lives in the `kshetrapal-pgdata` volume (survives
restarts). If a local PostgreSQL already uses 5432, set `KSHETRAPAL_DB_PORT` (e.g. `55432`) in `.env` and use that port in
`KSHETRAPAL_DB_URL`.

## 2. Start the Python engine

```powershell
cd services/ai-geo-engine
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Check: `curl http://127.0.0.1:8000/api/v1/assessment/health`

## 3. Start the core API

```powershell
cd services/core-api
# load .env into this PowerShell session (Spring Boot does not read .env itself)
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
$env:KSHETRAPAL_ENGINE_BASE_URL = "http://127.0.0.1:8000"
mvn spring-boot:run
```

Flyway migrates the database on start. Check: `curl http://127.0.0.1:8080/actuator/health`

**Windows note (user names with a space).** Windows then gives the temp folder an 8.3 short name
(`C:\Users\ABCDEF~1\AppData\Local\Temp`). Java's NIO selectors create a Unix-domain socket there and fail
with `Unable to establish loopback connection`, which breaks the engine HTTP client at startup.
`mvn spring-boot:run` and `mvn test` already pass `-Djdk.net.unixdomain.tmpdir=<project>/target`. When running
the jar directly, pass it yourself:

```powershell
java "-Djdk.net.unixdomain.tmpdir=$PWD\target" -jar target\core-api-6.0.0.jar
```

**Time zone.** The service pins the JVM to UTC at startup. All stored timestamps are UTC, and this stops
the PostgreSQL driver from sending a legacy zone alias such as `Asia/Calcutta`, which the PostgreSQL 18
image rejects at connection time.

## 4. Try it

See [06_api_endpoints.md](06_api_endpoints.md) for request bodies. The synthetic parcel
`SYN-PB-LDH-000001` is known to the engine's synthetic providers; register it with a boundary first.

## Tests

```powershell
cd services/core-api
mvn test
```

Runs unit tests, `@WebMvcTest` controller tests and the Testcontainers integration tests (`*IT`), which
start a throwaway `postgis/postgis:18-3.6` container with generated credentials and a stub engine. Without
Docker the integration tests are skipped (reported as skipped, not passed).

Python regression tests:

```powershell
cd services/ai-geo-engine
.\.venv\Scripts\python.exe -m pytest -q
```

## Phase 7: Keycloak

`docker compose up -d` now also starts Keycloak on `127.0.0.1:8180`, and the Core API needs
`KSHETRAPAL_SECURITY_ISSUER_URI`. Setup, `.env` keys and the admin console are described in
[../06-security/06_secure_local_development.md](../06-security/06_secure_local_development.md).

