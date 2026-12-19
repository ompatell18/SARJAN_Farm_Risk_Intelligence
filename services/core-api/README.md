# Kshetrapal Core API (Phase 7)

Spring Boot 4.1 / Java 25 backend for parcels, loan applications, stored assessments, officer decisions and
an append-only audit trail, on PostgreSQL 18 + PostGIS. Assessments are produced by the Python engine
(`services/ai-geo-engine`); this service contains no ML or indicator logic.

> **Phase 7:** every `/api/v1/**` endpoint requires a Keycloak access token (OAuth 2.0 resource server, RS256,
> issuer + audience checks) with role-based rules. Local Keycloak runs in development mode: **not production-ready**,
> see [`docs/06-security/`](../../docs/06-security/08_limitations_and_production_checklist.md).
> All data is synthetic. Kshetrapal never approves or rejects loans; officers record decisions.

Quick start (details in [`docs/05-backend/05_environment_and_local_setup.md`](../../docs/05-backend/05_environment_and_local_setup.md)):

```powershell
Copy-Item .env.example .env          # replace every change-me-local-only value
docker compose up -d                 # PostGIS on 127.0.0.1:${KSHETRAPAL_DB_PORT} + Keycloak on 127.0.0.1:8180
# start the Python engine on 127.0.0.1:8000, load .env into the shell, then:
mvn spring-boot:run                  # http://127.0.0.1:8080
mvn test                             # unit, controller, security, PostGIS and real-Keycloak Testcontainers tests
```

Documentation: [`docs/05-backend/`](../../docs/05-backend/)

1. [Architecture](../../docs/05-backend/01_architecture.md)
2. [Database schema and ER diagram](../../docs/05-backend/02_database_schema.md)
3. [Flyway migrations](../../docs/05-backend/03_flyway_migrations.md)
4. [FastAPI integration](../../docs/05-backend/04_fastapi_integration.md)
5. [Environment and local setup](../../docs/05-backend/05_environment_and_local_setup.md)
6. [API endpoints](../../docs/05-backend/06_api_endpoints.md)
7. [Security and known limitations](../../docs/05-backend/07_security_and_limitations.md)

Security documentation (Phase 7): [`docs/06-security/`](../../docs/06-security/)

1. [Keycloak architecture and flow](../../docs/06-security/01_keycloak_architecture.md)
2. [Realm and client setup](../../docs/06-security/02_realm_and_client_setup.md)
3. [User and role management](../../docs/06-security/03_user_and_role_management.md)
4. [Authorization matrix](../../docs/06-security/04_authorization_matrix.md)
5. [JWT validation](../../docs/06-security/05_jwt_validation.md)
6. [Secure local development](../../docs/06-security/06_secure_local_development.md)
7. [API authentication examples](../../docs/06-security/07_api_authentication_examples.md)
8. [Identity records, limitations, production checklist](../../docs/06-security/08_limitations_and_production_checklist.md)
