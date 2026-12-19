# 01 · Keycloak architecture (Phase 7)

Kshetrapal uses **Keycloak** as its only identity provider. The Java Core API (`services/core-api`) is an
**OAuth 2.0 resource server**: it never sees a password, never issues tokens and keeps no user table. It accepts
an access token only if Keycloak signed it for this API, then authorizes each request by role.
The Python engine (`services/ai-geo-engine`) has **no authentication of its own**. It is an internal service
that only the Core API calls, bound to loopback. It must never be exposed directly; see
[08_limitations_and_production_checklist.md](08_limitations_and_production_checklist.md).

## Request flow

```mermaid
sequenceDiagram
    autonumber
    actor U as User (browser / CLI)
    participant KC as Keycloak (realm "kshetrapal")
    participant API as Java Spring Boot Core API
    participant AZ as Authorization (Spring Security)
    participant BIZ as Business API (controllers + services)
    participant ENG as Python engine (internal)

    U->>KC: Login (browser: Authorization Code + PKCE via kshetrapal-web)
    KC-->>U: Access token (RS256 JWT, 5 min) with sub, realm_access.roles, aud=kshetrapal-backend
    U->>API: HTTPS request + Authorization: Bearer <token>
    API->>KC: Fetch realm signing keys (JWKS), cached
    API->>API: Validate signature (RS256), iss, aud, exp/nbf, sub
    alt token missing or invalid
        API-->>U: 401 problem+json (UNAUTHENTICATED / INVALID_TOKEN)
    end
    API->>AZ: Roles mapped from realm_access.roles → ROLE_*
    AZ->>AZ: @PreAuthorize rule for the endpoint
    alt role not permitted
        AZ-->>U: 403 ACCESS_DENIED (audited with user id + roles)
    end
    AZ->>BIZ: Authorized call; actor = token sub
    BIZ->>ENG: (assessments / model info only)
    BIZ-->>U: Response; audit event records actor, roles, outcome, request id
```

Short form: **User → Keycloak login → Access token → Java Spring Boot → Authorization → Business API**.

## Components

| Piece | Where | Role |
|---|---|---|
| Keycloak 26.4 (`quay.io/keycloak/keycloak:26.4`) | `services/core-api/docker-compose.yml`, service `keycloak` | Identity provider, user and role store, token issuer |
| Realm import | `infra/keycloak/import/kshetrapal-realm.json` | Reproducible realm: roles, clients, dev users. Secrets come from `${ENV}` placeholders |
| `SecurityConfig` | `core-api/.../security/SecurityConfig.java` | Filter chain, JWT decoder, validators, CORS |
| `KeycloakRoleConverter` | `.../security/KeycloakRoleConverter.java` | `realm_access.roles` → `ROLE_ADMIN` … (only the 4 Kshetrapal roles) |
| `Roles` | `.../security/Roles.java` | Role names and every `@PreAuthorize` rule: the authorization matrix in code |
| `JwtActorProvider` | `.../security/JwtActorProvider.java` | The acting user (`sub`, username, roles) for decisions and audit |
| 401/403 handlers | `ProblemAuthenticationEntryPoint`, `ProblemAccessDeniedHandler`, `AccessDeniedRecorder` | Safe problem documents, 403 audit |

## Design decisions

* **Stateless bearer tokens.** There are no sessions and no cookies, so CSRF protection does not apply and is
  disabled. CORS is an explicit allow-list.
* **Identity = `sub`.** The Keycloak user id is stable across username changes. `preferred_username` is
  stored only for display.
* **Realm roles, not client roles.** There are four realm roles with the same names as the application roles.
  Every other role in a token (`offline_access`, `default-roles-kshetrapal`, client roles) grants nothing.
* **Authorization lives in the backend**, per endpoint, in two layers: URL role rules in the filter chain
  (before body validation) and method security (`@PreAuthorize`). Unknown paths are denied.
* **User administration stays in Keycloak.** The business API has no user or role endpoints and does not
  proxy the Keycloak admin API. Admins use the Keycloak admin console or `kcadm.sh`; see
  [03_user_and_role_management.md](03_user_and_role_management.md).
* **No custom authentication.** There are no API keys, basic auth, trusted identity headers or passwords in
  PostgreSQL.
