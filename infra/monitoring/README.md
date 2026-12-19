# Monitoring

Starter config for Kshetrapal production observability.

| File | Purpose |
|---|---|
| `prometheus.yml` | Scrape configuration: Core API, Keycloak, Kong, Postgres. |
| `rules/` | Alert rules (add as alerts are wired). |
| `exporters/` | Sidecar configs (postgres_exporter, redis_exporter). |

## Required toggles in production

- **Core API**: add `prometheus` to `management.endpoints.web.exposure.include` (keep the endpoint internal — do not expose through Kong).
- **Keycloak**: start with `KC_METRICS_ENABLED=true`.
- **Kong**: enable the `prometheus` plugin globally.

## What is NOT covered yet

- Grafana dashboards (import `grafana/dashboards/*.json` once added).
- Loki/log aggregation.
- Trace export (OpenTelemetry collector).

These are deliberately left as follow-up: get metrics first, add dashboards once the service is running under real load.
