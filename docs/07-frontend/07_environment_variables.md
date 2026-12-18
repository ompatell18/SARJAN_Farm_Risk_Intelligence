# 07 · Environment variables

Only variables prefixed `VITE_` are exposed to the browser bundle. **None of them is secret**: the `sarjan-web`
client is public and uses PKCE; there is no client secret, API key or password in the frontend.

| Variable | Default (`.env.example`) | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8080` | Java Core API origin (never the Python engine) |
| `VITE_KEYCLOAK_URL` | `http://localhost:8180` | Keycloak base URL |
| `VITE_KEYCLOAK_REALM` | `sarjan` | Realm |
| `VITE_KEYCLOAK_CLIENT_ID` | `sarjan-web` | Public PKCE client |
| `VITE_API_TIMEOUT_MS` | `45000` | Per-request timeout (min 1000) |

Copy `.env.example` to `.env.local` (git-ignored). Missing values stop the app at start-up with a clear message.

Related backend/realm settings that must match:

| Setting | Where | Value for local dev |
|---|---|---|
| `SARJAN_CORS_ALLOWED_ORIGINS` | `services/core-api/.env` | `http://localhost:5173` |
| `SARJAN_WEB_REDIRECT_URI` / `SARJAN_WEB_ORIGIN` | Keycloak realm import placeholders | `http://localhost:5173/*` / `http://localhost:5173` |
