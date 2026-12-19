# kshetrapal Helm chart

Deploys the two Kshetrapal services (`core-api`, `ai-geo-engine`) into Kubernetes, with optional upstream
subcharts for Keycloak, PostgreSQL (PostGIS), Redis and Kong.

## What this ships

- Deployments + Services for `core-api` and `ai-geo-engine` with security-hardened defaults
  (non-root, read-only rootfs, dropped caps, probes against `/actuator/health/{liveness,readiness}` for
  the Core API and `/health` for the engine).
- Values for the Redis-backed per-user rate limit (`KSHETRAPAL_RATE_LIMIT_STORE=redis`) and the production
  fail-fast CORS check (`KSHETRAPAL_SECURITY_REQUIRE_CORS=true`).
- NetworkPolicy: default-deny plus explicit allows (Kong → Core API → engine / DB / Redis / Keycloak,
  Prometheus → Core API).
- ServiceMonitor for the Prometheus Operator.
- Pinned subchart dependencies (keycloakx, bitnami/postgresql, bitnami/redis, kong/kong), each **off by
  default** so you can plug Kshetrapal into existing cluster services.

## First-time install

```bash
helm dependency update infra/helm/kshetrapal
helm install kshetrapal infra/helm/kshetrapal \
  --namespace kshetrapal --create-namespace \
  --values values-production.yaml
```

If Prometheus Operator is not installed, set `serviceMonitor.enabled: false`.
If the cluster does not support NetworkPolicy, set `networkPolicy.enabled: false` (and make up for it
with namespace isolation or a service mesh).

## Secrets

Every credential comes from a Secret referenced by `coreApi.envFromSecret`. Required keys:

```
KSHETRAPAL_DB_URL
KSHETRAPAL_DB_USERNAME            # kshetrapal_runtime
KSHETRAPAL_DB_PASSWORD
KSHETRAPAL_DB_MIGRATION_USERNAME  # kshetrapal_owner (schema owner)
KSHETRAPAL_DB_MIGRATION_PASSWORD
KSHETRAPAL_SECURITY_ISSUER_URI
KSHETRAPAL_CORS_ALLOWED_ORIGINS   # comma-separated
KSHETRAPAL_ENGINE_BASE_URL
SPRING_DATA_REDIS_PASSWORD    # if your Redis has one
```

Use ExternalSecrets / Sealed Secrets / Vault — never commit these to Git.

## Kong declarative config

When `kong.enabled: true`, the chart expects a ConfigMap named `kshetrapal-kong-declarative` holding
`infra/gateway/kong.yml`:

```bash
kubectl -n kshetrapal create configmap kshetrapal-kong-declarative \
  --from-file=kong.yml=infra/gateway/kong.yml
```
