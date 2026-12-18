# 06 · Testing report (2026-12-18)

All data is synthetic. No real borrower or land-record data was used.

## Automated (frontend)

`npx vitest run`: **10 files, 134 tests, 134 passed** (previously 91; 43 new).
`npx tsc -b --noEmit`: clean.

MapLibre needs WebGL, which jsdom lacks, so component tests use `src/test/fakeMaplibre.ts`. This is a recording test
double that captures sources, layer visibility, `fitBounds`, zoom and handlers. msw serves a small fake vector style.

| Area | Tests |
|---|---|
| `src/lib/geo.test.ts` (22) | valid POLYGON / MULTIPOLYGON / holes / whitespace; 7 invalid WKT cases (empty, LINESTRING, unclosed, too few points, non-numeric, unbalanced parentheses, out-of-range); lat/lon warning; WKT round-trip; area within 1 % of PostGIS; holes subtract; bbox + centroid; self-intersection found at the crossing point; API limit previews (crossing, < 0.01 ha, > 1° span, > 100 ha); drawing reducer: draw, finish rules, undo/cancel, move (closing point follows), insert, delete with 3-corner floor, MultiPolygon parts, delete part, clear, load |
| `src/pages/__tests__/gis.test.tsx` (21) | WKT render + fit + estimate + typed text preserved; MultiPolygon render; invalid WKT and self-intersection messages (outline still drawn as lines); draw polygon by clicks → WKT; drag / mid-point insert / button and keyboard delete / 3-corner floor; clear and redraw; delete one part of a MultiPolygon; layer switching (visibility only, one map instance, parcel data unchanged, parcel layers on top, attribution changes); fit and zoom buttons; satellite tile failure doesn't block; map removed on unmount; registration of a drawn boundary sends once on double-click and shows API values; API 422 and 409 shown; stored parcel read-only, "Use as new boundary" clears ID; four role/route denials create no map; read-only map for RISK_ANALYST on record page; responsive grid classes |
| Existing suites (91) | unchanged and passing, including the parcel registration regression test (WKT sent unchanged) |

Java (210) and Python (298) suites were **not re-run**: no backend, engine or model file was changed.

## Production build

`npm run build`: success.

| Chunk | Size | gzip |
|---|---|---|
| `index-*.js` (app shell, loaded on every page) | 433.05 kB | 134.91 kB (was 432.85 / 134.83) |
| `mapEngine-*.js` (MapLibre, parcel pages only) | 1,125.14 kB | 308.11 kB |
| `maplibre-gl-worker-*.js` (tile worker) | 523.14 kB | n/a |
| `ParcelMap-*.js` / `.css` | 18.85 kB / 71.24 kB | 7.55 / 10.25 kB |
| `ParcelWorkspace-*.js` | 21.00 kB | 7.54 kB |

The bundle contains no engine URL and no API key. The only new external hosts are `tiles.openfreemap.org`,
`tiles.maps.eox.at` and `{a,b,c}.tile.opentopomap.org`. The production bundle itself was not served in a browser;
Keycloak only accepts the dev origin `http://localhost:5173`. Live testing used the Vite dev server.

## Live verification (dev-officer, Vite dev server, real Core API / PostGIS / Keycloak)

| # | Check | Result | Screenshot |
|---|---|---|---|
| 1 | WKT entered → parsed, drawn, auto-fitted; panel ≈ 6.3914 ha, declared 6.4 ha, −0.1 % | ✔ | `01_street_wkt_preview.jpg` |
| 2 | Satellite: EOX Sentinel-2 tiles loaded (HTTP 200), fields visible, soft at 10 m | ✔ | `02_satellite.jpg` |
| 3 | Hybrid: imagery + OpenFreeMap roads | ✔ | `03_hybrid.jpg` |
| 4 | Terrain: OpenTopoMap tiles (HTTP 200) | ✔ | `04_terrain.jpg` |
| 5 | Tile requests: EOX 2/2, OpenTopoMap 9/9, OpenFreeMap 25/25 OK; one map canvas throughout; WKT byte-identical after switching | ✔ | n/a |
| 6 | Registered **SYN-GIS-DEMO-0001**: API area 6.3712 ha, stored MultiPolygon, read-only afterwards | ✔ | `05_registered_api_area.jpg` |
| 7 | Drawing: 4 clicks → Finish → WKT filled, map fitted | ✔ | `06_drawing_in_progress.jpg` |
| 8 | Vertex drag (area updated to ≈ 6.4031 ha), mid-point insert (5 → 6 vertices) | ✔ | `07_vertex_drag_edit.jpg` |
| 9 | Same ID submitted with a new shape → **409**, "never silently overwritten"; DB row unchanged (6 points, 6.3712 ha, `updated_at` = `created_at`) | ✔ | `08_duplicate_id_409.jpg` |
| 10 | Bow-tie → API **422** "Self-intersection near (75.731500 30.961250)"; nothing stored | ✔ | `09_api_422_self_intersection.jpg` |
| 11 | Bow-tie outline visible after the fix; browser reports the same crossing point | ✔ | `10_bowtie_outline_visible.jpg` |
| 12 | `/parcels/SYN-GIS-DEMO-0001`: read-only map on satellite, record values from API | ✔ | `11_record_page_readonly_satellite.jpg` |
| 13 | Tablet (768 × 1024): map first, full width; MULTIPOLYGON two parts drawn | ✔ | `12_tablet_multipolygon.jpg` |

Database effect of the live run: **one** new synthetic row (`SYN-GIS-DEMO-0001`); parcels 8 → 9. No existing
record was modified. `SYN-GIS-DEMO-0002` (bow-tie) was rejected and not stored.

## Defects found live and fixed

1. **Map stayed on "Loading map…"**: MapLibre 6 starts a separate worker file that Vite's dependency
   pre-bundling could not locate. Fixed with `mapEngine.ts` (`?worker&url` + `setWorkerUrl`) and
   `worker.format: 'es'`.
2. **Map canvas collapsed to 300 px**: `maplibre-gl.css` sets `position: relative` on the container and,
   being unlayered CSS, overrides Tailwind's `absolute inset-0`. Fixed with a positioned wrapper.
3. **Bow-tie not drawn**: zero-net-area rings are dropped by the GeoJSON tiler. Fixed by drawing the outline
   from ring lines (test added).
4. **Self-intersection position**: the preview reported a corner instead of the crossing point. Fixed to compute
   the crossing (test asserts it).

None of these could be caught in jsdom (no WebGL, no CSS cascade), which is why the live run matters.
