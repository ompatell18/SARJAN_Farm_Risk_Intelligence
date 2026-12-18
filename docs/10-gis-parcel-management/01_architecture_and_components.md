# 01 · Architecture and components

## Data flow

```
 WKT textarea ──parseWkt──► GeoJSON ──load──► draw state (pure reducer) ──drawGeometry──► GeoJSON ──► ParcelMap
      ▲                                              │  ▲                                              │
      └──────────────toWkt (only when the map edits)─┘  └──── map clicks / drags / keyboard ◄──────────┘

 Register ──► POST /api/v1/parcels { parcelId, boundaryWkt (text exactly as entered or generated), … }
          ◄── 201 ParcelResponse (PostGIS geodesic area, centroid, stored MULTIPOLYGON)  → shown read-only
          ◄── 400/422 problem+json (API validation messages)  → listed verbatim
          ◄── 409 duplicate parcel ID                         → "already exists, never silently overwritten"
```

* The browser parses and previews; **the API validates and measures**. The panel labels every number with its
  source: "Area (browser estimate) ≈ …" before registration, "Area (computed by API)" afterwards.
* Typed WKT is never rewritten. WKT is regenerated only when the shape is changed *on the map* (7 decimals,
  about 1 cm).

## Components

| File | Role |
|---|---|
| `frontend/src/components/map/ParcelMap.tsx` | The map. Created once per page (`useEffect`, dynamic import), removed on unmount. Shows parcel fill + outline, edit handles, layer switcher, zoom/fit buttons, attribution, empty state, tile-failure banner, WebGL-unavailable fallback. |
| `frontend/src/components/map/mapEngine.ts` | Loads `maplibre-gl` and points it at its web worker bundled by Vite (`?worker&url`). |
| `frontend/src/components/map/basemaps.ts` | The four basemaps: source URLs, attribution text and honest notes. Overridable with `VITE_MAP_*`. |
| `frontend/src/components/parcel/ParcelWorkspace.tsx` | Three-column workspace: tools (find / new boundary form), map, info panel. Owns form state, draw state, submission. |
| `frontend/src/components/parcel/ParcelInfoPanel.tsx` | Parcel ID, village/district/state ("Not recorded" when absent: nothing invented), computed vs declared area and difference, validation status, centroid, geometry type and vertex count, CRS, current layer. |
| `frontend/src/lib/geo.ts` | WKT parser, GeoJSON → WKT, bbox, area and centroid estimates, self-intersection finder, preview review against the API's limits. |
| `frontend/src/lib/drawing.ts` | Pure reducer for drawing and editing: start, add, undo, finish, cancel, select, move, insert, delete, delete part, load, clear. |

No drawing plug-in (mapbox-gl-draw, terra-draw) was added: the reducer is ~150 lines, fully unit-tested, and
avoids a second dependency.

## Layout

* Desktop (`xl`, ≥ 1280 px): left tools 21 rem | map | right info panel 19 rem, map height fills the viewport.
* Tablet (`md`, 768–1279 px): map first and full width, tools and info panel side by side below.
* Narrow screens: single column, map first.

The existing page shell, navigation and design tokens are unchanged; the map card uses the same `panel`,
`line` and `brand` tokens as the other cards.

## Routes and roles (unchanged guards)

| Route | Guard | Map |
|---|---|---|
| `/parcels` | `parcelManagement` (ADMIN) | Workspace, "Find parcel" tab first |
| `/parcels/new` | `registerParcel` (LOAN_OFFICER, ADMIN) | Workspace, "New boundary" tab first |
| `/parcels/:id` | `viewParcel` (all roles) | Read-only map under the parcel record |

The "New boundary" tab is only offered when `canAccess(registerParcel)` is true. Denied routes render the
existing "not available for your role" screen and create no map (tested).

## Files changed

Created:
`frontend/src/lib/geo.ts`, `frontend/src/lib/drawing.ts`, `frontend/src/lib/geo.test.ts`,
`frontend/src/components/map/{ParcelMap.tsx, basemaps.ts, mapEngine.ts}`,
`frontend/src/components/parcel/{ParcelWorkspace.tsx, ParcelInfoPanel.tsx}`,
`frontend/src/test/fakeMaplibre.ts`, `frontend/src/pages/__tests__/gis.test.tsx`, this folder.

Modified:
`frontend/package.json` + `package-lock.json` (`maplibre-gl`), `frontend/vite.config.ts` (`worker.format: 'es'`),
`frontend/src/test/setup.ts` (map test double, style handler),
`frontend/src/pages/{ParcelRegisterPage, ParcelManagementPage, ParcelDetailPage}.tsx`,
`frontend/.env.example` (optional `VITE_MAP_*`, commented out), `frontend/README.md`.

Not changed: Java Core API, Python engine, risk model, database schema, Keycloak realm, existing records.
