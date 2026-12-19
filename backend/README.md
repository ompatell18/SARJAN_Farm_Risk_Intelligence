# backend/

Required folder for the hackathon deployment portal. The actual Spring Boot
sources live in [`services/core-api/`](../services/core-api). This folder holds
the production `Dockerfile`, built with `context: .` (repo root) so it can
`COPY services/core-api/...` cleanly.
