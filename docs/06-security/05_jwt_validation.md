# 05 · JWT validation

Implemented in `SecurityConfig.jwtDecoder` and `SecurityConfig.tokenValidator` with Spring Security's
`NimbusJwtDecoder`.

| Check | How | Failure |
|---|---|---|
| Token present, `Authorization: Bearer` | `BearerTokenAuthenticationFilter`; query-string and form tokens are not accepted | 401 `UNAUTHENTICATED` |
| Well-formed JWS | Nimbus parser | 401 `INVALID_TOKEN` |
| Signature | **RS256 only** (`jwsAlgorithm(RS256)`), key chosen by `kid` from the JWKS at `KSHETRAPAL_SECURITY_JWK_SET_URI` (default `<issuer>/protocol/openid-connect/certs`). Keys are cached and refetched on an unknown `kid` (key rotation) | 401 |
| Unsigned (`alg: none`), HS256 with the public key as secret (algorithm confusion), other keys with the right `kid` | Rejected by the RS256-only JWS key selector | 401 |
| `exp` | Required (`JwtClaimValidator`), not in the past (`JwtTimestampValidator`, 30 s skew `KSHETRAPAL_SECURITY_CLOCK_SKEW`) | 401 |
| `nbf` | Not in the future | 401 |
| `iss` | Exactly `KSHETRAPAL_SECURITY_ISSUER_URI` (`JwtIssuerValidator`), with no trailing-slash tolerance and no other realm | 401 |
| `aud` | Must contain `KSHETRAPAL_SECURITY_AUDIENCE` (`kshetrapal-backend`) | 401 |
| `sub` | Present and non-blank | 401 |
| Roles | `realm_access.roles` ∩ {ADMIN, LOAN_OFFICER, CREDIT_MANAGER, RISK_ANALYST} → `ROLE_*` | 403 on protected endpoints |

JWKS fetches use 3 s connect and 5 s read timeouts. If Keycloak is unreachable and no key is cached, requests
get 401 (fail closed), never a bypass.

## Safe responses

* 401 bodies are `application/problem+json` with `code` (`UNAUTHENTICATED` or `INVALID_TOKEN`), a fixed
  `detail` and `requestId`. They carry no token, claim values, validator message or stack trace.
  `WWW-Authenticate: Bearer realm="kshetrapal"` (plus `error="invalid_token"` when a token was sent).
* 403 bodies are `code: ACCESS_DENIED` with a fixed detail. Officer spoofing returns `OFFICER_IDENTITY_MISMATCH`.
* The server log line for a rejected token names the failed check (for example
  `JwtValidationException: ... The aud claim is not valid`) and never the token. Anything token-shaped is
  dropped from the message.

## Identity headers

No request header is treated as identity: `X-User-Id`, `X-Roles`, `X-Forwarded-User` and others are ignored
(tested). A future API gateway (Kong, later phase) must forward the bearer token, not replace it with
headers.

## Tests

`TokenValidationTest` (23 cases, real RS256 tokens via an in-process JWKS): no token, expired, no `exp`, future
`nbf`, three wrong issuers, three wrong or missing audiences, audience list containing the backend, no `sub`,
impostor key with the same `kid`, `alg: none`, HS256 confusion, tampered payload, four malformed strings, Basic
scheme, empty Bearer, query-string token, ignored identity headers, a role-less token, unknown paths, and CORS.
`KeycloakIT` repeats the essentials with tokens from a real Keycloak 26.4.
