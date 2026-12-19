# 01 · Frontend architecture (Phase 8)

The Kshetrapal web app (`frontend/`, package `kshetrapal-web` 8.0.0) is a single-page application that talks **only** to the
Java Core API (`/api/v1/**`). It never calls the Python assessment engine, and it never decides authorization:
the Core API enforces every rule from `docs/06-security/04_authorization_matrix.md` on every request.

```
Browser ──(Authorization Code + PKCE)──▶ Keycloak :8180 (realm kshetrapal, client kshetrapal-web)
   │
   └──(Bearer access token, CORS)──▶ Java Core API :8080 ──▶ Python engine :8000 (server-side only)
```

## Stack

| Concern | Choice |
|---|---|
| Language / build | TypeScript 7 (strict), Vite 8 |
| UI | React 19, Tailwind CSS 4 (design tokens in `src/index.css`), lucide-react icons |
| Routing | React Router 8 (`createBrowserRouter`) |
| Server state | TanStack Query 5 |
| Identity | keycloak-js 26 (public client, PKCE S256) |
| Tests | Vitest 5, Testing Library, MSW 3 (controlled API mocks), jsdom |

No paid UI libraries or services are used.

## Source layout (`frontend/src`)

| Path | Responsibility |
|---|---|
| `config/env.ts` | Reads `VITE_*` variables; fails fast when one is missing |
| `auth/authClient.ts` | `AuthClient` interface + `KeycloakAuthClient` (init, refresh, login, logout, session-lost callback) |
| `auth/AuthProvider.tsx` | Login status only (`initializing · authenticated · expired · error`); exposes a `TokenSource` |
| `auth/AuthGate.tsx` | Sign-in, session-expired and identity-service-down screens |
| `auth/RequireScreen.tsx` | UX route guard using roles from `GET /api/v1/me` |
| `api/client.ts` | The single HTTP client: token, timeout, JSON, problem+json → `ApiError`, 401 refresh-and-retry |
| `api/types.ts` | TypeScript mirrors of the Java DTOs |
| `api/endpoints.ts` | One function per Core API endpoint |
| `api/queries.ts` | TanStack Query hooks and mutations |
| `api/errors.ts` | `ApiError` and plain-language messages per error code |
| `lib/access.ts` | Screen → roles map and sidebar items (UX mirror of the backend matrix) |
| `lib/engine.ts` | Defensive reader of the engine `result` (never turns missing data into 0) |
| `lib/override.ts` | Mirror of `DecisionService.isOverride` (to ask for the reason up front) |
| `lib/wkt.ts`, `lib/loanTerms.ts` | Client-side input checks mirroring bean validation; inputs are never altered |
| `components/ui` | Buttons, cards, badges, forms, tables, pagination, alerts, stepper |
| `components/layout` | App shell: sidebar (drawer below 1024 px), top bar with identity and sign-out |
| `components/assessment` | Risk estimate / no-score panel, SHAP explanation, indicators, provenance, warnings, disclaimers, decision, model info |
| `pages/` | One component per route |
| `test/` | MSW server, fixtures (synthetic data), render helpers |

## Data flow

1. `main.tsx` builds `KeycloakAuthClient` from config and renders `<App>`.
2. `AuthProvider` initialises Keycloak (`login-required`). Until it resolves, `AuthGate` shows "Signing you in…".
3. `ApiProvider` builds the `ApiClient` with the auth `TokenSource` and a `QueryClient`.
4. `AppShell` loads `GET /api/v1/me`; its `roles` drive the sidebar and route guards. No role is ever chosen in or
   stored by the frontend.
5. Pages read and write through query hooks. Mutations invalidate the affected lists.

## Design

Deep-green sidebar (`brand-900`) on neutral surfaces (`surface #f6f7f4`, `panel #fff`); risk colours are used only
for risk meaning (Low green, Medium amber, High red). Inter / Segoe UI typography; focus-visible outlines; reduced
motion respected; tables scroll horizontally on narrow screens; sidebar becomes a drawer below 1024 px.
