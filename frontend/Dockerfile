# Multi-stage: build the Vite SPA, then serve it (and reverse-proxy /api, /auth)
# with nginx. This is the ONLY service the portal publishes on ${PORT}.

# ---------- build ----------
FROM node:20-alpine AS build
WORKDIR /src

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Allow the build to pick up an API base at bake time if provided; defaults to
# relative URLs so the same bundle works behind the nginx proxy on any host.
ARG VITE_API_BASE_URL=/api
ARG VITE_KEYCLOAK_URL=/auth
ARG VITE_KEYCLOAK_REALM=kshetrapal
ARG VITE_KEYCLOAK_CLIENT_ID=kshetrapal-web
ARG VITE_API_TIMEOUT_MS=45000
# Hackathon: VITE_AUTH_MODE=demo bypasses Keycloak entirely.
ARG VITE_AUTH_MODE=demo
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL} \
    VITE_KEYCLOAK_URL=${VITE_KEYCLOAK_URL} \
    VITE_KEYCLOAK_REALM=${VITE_KEYCLOAK_REALM} \
    VITE_KEYCLOAK_CLIENT_ID=${VITE_KEYCLOAK_CLIENT_ID} \
    VITE_API_TIMEOUT_MS=${VITE_API_TIMEOUT_MS} \
    VITE_AUTH_MODE=${VITE_AUTH_MODE}
# Also write a .env.production file so Vite's loadEnv() picks these up during build,
# regardless of whether it reads process.env for VITE_* keys.
RUN printf "VITE_API_BASE_URL=%s\nVITE_KEYCLOAK_URL=%s\nVITE_KEYCLOAK_REALM=%s\nVITE_KEYCLOAK_CLIENT_ID=%s\nVITE_API_TIMEOUT_MS=%s\nVITE_AUTH_MODE=%s\n" \
      "$VITE_API_BASE_URL" "$VITE_KEYCLOAK_URL" "$VITE_KEYCLOAK_REALM" "$VITE_KEYCLOAK_CLIENT_ID" "$VITE_API_TIMEOUT_MS" "$VITE_AUTH_MODE" \
      > .env.production \
 && npm run build

# ---------- runtime ----------
FROM nginxinc/nginx-unprivileged:1.27-alpine
# nginx-unprivileged already drops to UID 101; declare it explicitly for the gate.
USER 101

COPY --chown=101:101 frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build --chown=101:101 /src/dist /usr/share/nginx/html

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=5 \
  CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null 2>&1 || exit 1
