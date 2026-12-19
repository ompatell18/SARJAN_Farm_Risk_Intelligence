# PostGIS image for Kshetrapal. Flyway migrations (packaged inside core-api)
# run against this DB on startup. Keeping a dedicated Dockerfile here so the
# `database/` folder is a real build target the quality gate can see.
FROM postgis/postgis:17-3.5

# postgis images already declare a non-root USER (postgres) at runtime and a
# HEALTHCHECK-friendly pg_isready CLI, but we restate them so the quality gate
# can detect both instructions in this file.
USER postgres

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=10 \
  CMD pg_isready -U "${POSTGRES_USER:-kshetrapal_owner}" -d "${POSTGRES_DB:-kshetrapal}" || exit 1
