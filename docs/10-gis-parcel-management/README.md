# 10 · Interactive GIS parcel management map

Status: **built, tested and verified live on 2026-12-18. Awaiting review.** No further development phase started.

The parcel screens now have an interactive map. Officers can paste WKT or draw the boundary on the map, edit
corners, check it against four basemaps (Street, Satellite, Terrain, Hybrid) and register it through the
**existing** Java Core API. PostGIS still decides validity and computes the official area; the browser only
previews.

| Document | Contents |
|---|---|
| [01_architecture_and_components.md](01_architecture_and_components.md) | Components, data flow, routes and roles, files changed |
| [02_map_provider_configuration.md](02_map_provider_configuration.md) | Tile sources, `VITE_MAP_*` overrides, how basemap switching works |
| [03_tile_licensing_and_attribution.md](03_tile_licensing_and_attribution.md) | Licence of each source, attribution shown, what was rejected and why |
| [04_boundary_input_formats.md](04_boundary_input_formats.md) | WKT rules, drawing and editing controls, keyboard support |
| [05_geometry_conversion_and_validation.md](05_geometry_conversion_and_validation.md) | WKT ↔ GeoJSON, browser preview checks vs API rules, accuracy measured against PostGIS |
| [06_testing_report.md](06_testing_report.md) | Automated tests (134/134), production build, live verification with screenshots |
| [07_known_limitations.md](07_known_limitations.md) | What this does not do, honestly stated |
| [08_setup.md](08_setup.md) | Running it locally, offline/self-hosted tile options |
| [screenshots/](screenshots/) | 12 screenshots from the live run |

## Summary

* **Map library:** MapLibre GL JS 6.22.0 (BSD-3-Clause), the only new dependency. `npm audit`: 0 vulnerabilities.
  Lazy-loaded: the main bundle is unchanged in size (433 kB).
* **Tiles:** all free, no account, no API key, nothing secret in the frontend.
  Street = OpenFreeMap; Satellite = EOX Sentinel-2 cloudless 2024 (10 m, **non-commercial licence**);
  Terrain = OpenTopoMap; Hybrid = Sentinel-2 + OpenFreeMap roads/labels. All four were loaded live (HTTP 200).
* **Backend:** no new endpoint, no backend change. Registration uses `POST /api/v1/parcels`, lookup uses
  `GET /api/v1/parcels/{id}`, both with the Keycloak bearer token. Nothing is sent to the Python engine.
* **No silent overwrite:** stored parcels are shown read-only. "Use as new boundary" starts a *new*
  registration with an empty ID, and the API refuses a duplicate ID with 409 (verified live; the stored row was
  untouched).
