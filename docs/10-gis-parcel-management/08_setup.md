# 08 · Setup

Nothing extra is needed beyond the existing stack (PostGIS, Keycloak, Core API, frontend). No account, key or
paid service.

```powershell
cd frontend
npm ci                      # installs maplibre-gl 6.22.0 with the rest
npm run dev                 # http://localhost:5173 (must be this origin: Keycloak redirect URI)
```

Open `http://localhost:5173/parcels/new` as `dev-officer` (or `/parcels` as `dev-admin`).

Tests and build:

```powershell
npm test
npm run build
```

## Optional: self-hosted or alternative tiles

Set any of these in `frontend/.env.local` and restart Vite. They are public URLs, never secrets:

```
VITE_MAP_VECTOR_STYLE_URL=https://tiles.example.internal/styles/liberty
VITE_MAP_GLYPHS_URL=https://tiles.example.internal/fonts/{fontstack}/{range}.pbf
VITE_MAP_SATELLITE_TILES=https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg
VITE_MAP_SATELLITE_MAXZOOM=15
VITE_MAP_TERRAIN_TILES=https://tiles.example.internal/topo/{z}/{x}/{y}.png
```

The `s2cloudless_3857` line is the 2016 mosaic under CC BY 4.0, which permits commercial use. If you change the
source, update the attribution text in `frontend/src/components/map/basemaps.ts` to match the provider's
requirement.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Map says "Loading map…" forever, console "Worker failed to load" | Stale Vite dependency cache: stop Vite, delete `frontend/node_modules/.vite`, restart. |
| Banner "… tiles could not be loaded" | Provider unreachable (network, firewall, outage). Registration still works; try another mode. |
| "WebGL could not start" | Browser/GPU without WebGL. Use the WKT field; the API still validates. |
