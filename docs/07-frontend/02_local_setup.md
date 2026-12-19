# 02 · Local setup

## Prerequisites

* Node.js 24 (tested with 24.19.0) and npm 10
* Running locally (see `docs/05-backend` and `docs/06-security`):
  * PostGIS container (`kshetrapal-postgis`)
  * Keycloak on `http://localhost:8180` (`docker compose up -d keycloak` in `services/core-api`)
  * Python engine on `http://localhost:8000`
  * Java Core API **Phase 7 build** on `http://127.0.0.1:8080` (`powershell -File services/core-api/run-local.ps1`)
* Core API `.env` must contain `KSHETRAPAL_CORS_ALLOWED_ORIGINS=http://localhost:5173`.

## Install and run

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

Open <http://localhost:5173>. You are redirected to Keycloak; sign in as one of the realm's dev users
(`dev-officer`, `dev-manager`, `dev-analyst`, `dev-admin`; passwords are in `services/core-api/.env`, never in the frontend).

Use `localhost:5173` (not `127.0.0.1:5173`): the Keycloak client's redirect URIs and web origins and the API's CORS
origin are all registered for `http://localhost:5173`.

## Other commands

| Command | Purpose |
|---|---|
| `npm run typecheck` | TypeScript, no output |
| `npm test` | All Vitest tests (once) |
| `npm run test:watch` | Tests in watch mode |
| `npm run build` | Type-check and production build into `dist/` |
| `npm run preview` | Serve `dist/` on `localhost:5173` |

From the repository root the desktop-app launcher `.claude/launch.json` (`kshetrapal-web`) runs `npm --prefix frontend run dev`.
