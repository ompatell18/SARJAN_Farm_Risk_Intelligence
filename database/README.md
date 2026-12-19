# database/

Production PostGIS image for the hackathon deploy.

Flyway migrations are packaged inside the core-api JAR
(`services/core-api/src/main/resources/db/migration`) and run automatically at
backend startup, so no SQL is baked into this image.

The `migrations/` and `seed/` subfolders are reserved for future out-of-band
SQL bundles.
