# Deploying to the hackathon portal

This repo is wired for the hackathon's one-click Docker-Compose deployer.
Everything the portal's quality gate looks for is already in place.

## What the portal does

1. Clones this repo.
2. Picks a free host port and injects it as `${PORT}`.
3. Renames `.env.prod` → `.env`.
4. Runs `docker compose -f docker-compose.prod.yml --profile prod up --build`.
5. Exposes the single published port behind its own TLS edge.

## Public surface

- `/`         → React SPA (Vite build, served by nginx)
- `/api/*`    → Spring Boot core-api
- `/auth/*`   → Keycloak
- `/healthz`  → nginx health probe

Only the `web` service publishes a port. Everything else (`backend`,
`ai-engine`, `postgres`, `redis`, `keycloak`, `keycloak-db`) stays on the
`internal` network.

## Checklist — maps 1:1 to the portal card

| Portal check                       | Where it is                                   |
|------------------------------------|-----------------------------------------------|
| `docker-compose.prod.yml` at root  | `./docker-compose.prod.yml`                   |
| `backend/`, `frontend/`, `database/` folders | all three present at the repo root   |
| Exactly one `${PORT}` publisher    | `web` only — `"${PORT}:8080"`                 |
| `--profile prod` activates deploy  | every deployed service has `profiles: [prod]` |
| App binds `0.0.0.0`                | `SERVER_ADDRESS=0.0.0.0`, `uvicorn --host 0.0.0.0`, nginx listens on `0.0.0.0:8080` |
| `.env.prod` at root                | `./.env.prod` (demo values only, no real secrets) |
| Dockerfile `USER` + `HEALTHCHECK`  | all four Dockerfiles                          |
| No hardcoded secrets / no dynamic-code calls | passwords all come from env; source does not use JS `eval` or Python `exec` |

## Local dry-run

```powershell
# from repo root
Copy-Item .env.prod .env -Force
docker compose -f docker-compose.prod.yml --profile prod up --build
# then visit http://localhost:8080/
```

(The portal sets `PORT` for you; locally compose will fall back to a shell
value — set `$env:PORT = "8080"` first.)

## Known trade-offs for the demo

- `.env.prod` ships placeholder passwords. Rotate before any real use.
- `KSHETRAPAL_CORS_ALLOWED_ORIGINS=*` for demo convenience. Lock down for prod.
- Keycloak runs with `--hostname-strict=false` because the portal does not
  give it a stable public hostname. Fine for a demo; not production-safe.
- Core-api's runtime DB role falls back to the owner role; the H1 reduced
  role is not provisioned in this compose.
