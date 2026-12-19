# Kshetrapal web app (Phase 8)

React + TypeScript single-page app for Kshetrapal farm credit risk intelligence. It signs in with Keycloak
(`kshetrapal-web`, Authorization Code + PKCE) and calls only the Java Core API.

```powershell
npm ci
Copy-Item .env.example .env.local
npm run dev        # http://localhost:5173
npm test           # unit + component + workflow tests
npm run build      # production build into dist/
```

Full documentation: [`docs/07-frontend/`](../docs/07-frontend/).

## GIS parcel map

The parcel screens (`/parcels`, `/parcels/new`, `/parcels/:id`) use MapLibre GL JS with free, key-less tiles:
OpenFreeMap (street), EOX Sentinel-2 cloudless 2024 (satellite, 10 m, non-commercial licence), OpenTopoMap
(terrain), and satellite + OpenFreeMap labels (hybrid). The library is loaded lazily, only on those screens.
Tile URLs can be overridden with the optional `VITE_MAP_*` variables in `.env.example`.
Documentation: [`docs/10-gis-parcel-management/`](../docs/10-gis-parcel-management/).
