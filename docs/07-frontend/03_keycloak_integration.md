# 03 · Keycloak integration

## Client

The app uses the existing realm client **`kshetrapal-web`** (`infra/keycloak/import/kshetrapal-realm.json`):
public client, standard flow only, PKCE `S256` required, redirect URIs `http://localhost:5173/*`, web origin
`http://localhost:5173`, post-logout redirect `http://localhost:5173/*`, and an audience mapper adding
`kshetrapal-backend` so the Core API accepts its access tokens. No realm change was needed for Phase 8.

## Flow

1. `keycloak.init({ onLoad: 'login-required', pkceMethod: 'S256', checkLoginIframe: false, responseMode: 'fragment' })`.
2. Without a Keycloak session the browser is redirected to the Keycloak login page (Authorization Code + PKCE).
3. Keycloak returns a code in the URL fragment; keycloak-js exchanges it (with the PKCE verifier) for tokens.
4. Before every API request the client calls `updateToken(30)` (refresh when less than 30 s remain).
   `onTokenExpired` also refreshes proactively.
5. If the API still answers **401**, the client forces one refresh (`updateToken(-1)`) and retries once.
6. If refreshing fails (`onAuthRefreshError`), the Keycloak session ends (`onAuthLogout`), or the retry is also 401,
   the app shows **"Your session has ended"** with a *Sign in again* button. Nothing in the UI is left half-authenticated.
7. *Sign out* calls `keycloak.logout({ redirectUri: origin + '/' })`, ending the Keycloak SSO session.

`init` is memoised so React StrictMode's double effect cannot initialise the adapter twice.

## Token storage

* Access, refresh and ID tokens live **only in keycloak-js memory**. This app never writes tokens to
  `localStorage`, `sessionStorage` or cookies (a test asserts web storage stays empty while signed in).
* keycloak-js itself writes a short-lived `kc-callback-<state>` entry to `localStorage` while the login redirect is
  in flight (state, nonce and PKCE verifier; no tokens). It is removed when the callback is processed.
* Consequence: a page reload loses the in-memory tokens; the app silently signs in again through the Keycloak SSO
  cookie (on the Keycloak origin) without asking for the password while that session is valid.

## Separation of concerns

* No username/password form exists in the app; credentials are typed only on the Keycloak page.
* The frontend never decodes the token to decide roles. Identity and roles come from `GET /api/v1/me`, which the
  backend derives from the verified token.
* The `officerId` field of the decision request is never sent: the backend records the token subject.

## 401 vs 403

| Status | Meaning | UI behaviour |
|---|---|---|
| 401 `UNAUTHENTICATED` / `INVALID_TOKEN` | Token missing/expired/invalid | One refresh + retry, then session-expired screen |
| 403 `ACCESS_DENIED` | Valid user, role not permitted | "Not permitted" notice in place; user stays signed in |
