# 02 · Realm and client setup

Everything is defined in [`infra/keycloak/import/kshetrapal-realm.json`](../../infra/keycloak/import/kshetrapal-realm.json)
and imported on Keycloak's first start (`start-dev --import-realm`, strategy `IGNORE_EXISTING`). The file holds
**no secrets**. Passwords and the client secret are `${ENV}` placeholders that Keycloak resolves from the
container environment at import time.

## Realm `kshetrapal`

| Setting | Value | Why |
|---|---|---|
| `registrationAllowed` | `false` | No self-registration; accounts are created by an admin |
| `resetPasswordAllowed`, `loginWithEmailAllowed` | `false` | No email flows configured locally |
| `bruteForceProtected` | `true` | Temporary lockout after repeated failed logins |
| `passwordPolicy` | `length(12) and notUsername and notEmail` | Baseline; harden for production |
| `accessTokenLifespan` | `300` s | Short-lived bearer tokens |
| `revokeRefreshToken` | `true` | Refresh tokens are single-use |
| `sslRequired` | `external` | HTTPS required except from local/private addresses |

## Realm roles

`ADMIN`, `LOAN_OFFICER`, `CREDIT_MANAGER`, `RISK_ANALYST`: see [04_authorization_matrix.md](04_authorization_matrix.md).

## Clients

| Client | Type | Flows | Purpose |
|---|---|---|---|
| `kshetrapal-backend` | confidential, secret `${KSHETRAPAL_KC_BACKEND_CLIENT_SECRET}` | **none** (all disabled) | Represents the Core API as a token **audience**. Not used to log in |
| `kshetrapal-web` | public, PKCE `S256` | Authorization Code only | The future React frontend. Redirect URI and web origin come from `${KSHETRAPAL_WEB_REDIRECT_URI}` / `${KSHETRAPAL_WEB_ORIGIN}` (default `http://localhost:5173`) |
| `kshetrapal-dev-cli` | public | Direct access grant (password) | **Development only**: get tokens from a terminal or tests. Remove or disable outside development |

`kshetrapal-web` and `kshetrapal-dev-cli` each carry an **audience mapper** (`oidc-audience-mapper`,
`included.client.audience = kshetrapal-backend`). Their tokens therefore contain `aud: "kshetrapal-backend"`, which the
Core API requires. Tokens from any other client, such as `account` or `admin-cli`, lack it and are rejected
with 401. A test against a real Keycloak verifies this (`KeycloakIT`).

The realm defines no `clientScopes` array, so Keycloak creates its built-in scopes. `basic` provides `sub` and
`roles` provides `realm_access.roles`. That is why the audience mapper sits on the clients.

## Token contents (what the Core API reads)

| Claim | Use |
|---|---|
| signature (`alg: RS256`, `kid`) | Verified against `<issuer>/protocol/openid-connect/certs` |
| `iss` | Must equal `KSHETRAPAL_SECURITY_ISSUER_URI` exactly |
| `aud` | Must contain `KSHETRAPAL_SECURITY_AUDIENCE` (`kshetrapal-backend`) |
| `exp`, `nbf` | Required / checked, 30 s clock skew |
| `sub` | Required; the user identity stored in decisions and audit |
| `preferred_username` | Display only |
| `realm_access.roles` | Mapped to authorities (Kshetrapal roles only) |

## Hostname and issuer

In docker-compose, `KC_HOSTNAME=http://localhost:${KSHETRAPAL_KC_PORT}` fixes the issuer to
`http://localhost:8180/realms/kshetrapal`. Tokens requested from inside other containers still carry that issuer,
because `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true` affects only back-channel URLs. The Core API's
`KSHETRAPAL_SECURITY_ISSUER_URI` must be the same string.

## Changing the realm

Import runs only when the realm does not exist yet. To apply changes to the JSON, either recreate the local
store (`docker compose down` followed by `docker volume rm core-api_kshetrapal-kcdata`, **which deletes local users**),
or apply the change in the admin console. Then export it back into the file without secrets.
