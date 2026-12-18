# 02 · Map provider configuration

## Defaults (no configuration needed)

| Mode | Source | URL | Max native zoom |
|---|---|---|---|
| Street | OpenFreeMap "Liberty" vector style (OpenStreetMap data) | `https://tiles.openfreemap.org/styles/liberty` | 14 vector, rendered to 19 |
| Satellite | EOX Sentinel-2 cloudless 2024, Web Mercator WMTS | `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg` | 15 (over-zoomed beyond) |
| Terrain | OpenTopoMap | `https://{a,b,c}.tile.opentopomap.org/{z}/{x}/{y}.png` | 17 |
| Hybrid | Satellite raster + OpenFreeMap transportation, boundary and label layers | (as above) | 15 imagery |

All were probed without credentials on 2026-12-18 and returned HTTP 200; all four were then rendered live in
the app (see [06_testing_report.md](06_testing_report.md)).

## Overrides

Every URL can be replaced at build time; nothing in these variables is secret, and **no paid key may be put in a
`VITE_` variable**, because Vite ships them to the browser.

| Variable | Default |
|---|---|
| `VITE_MAP_VECTOR_STYLE_URL` | OpenFreeMap Liberty style |
| `VITE_MAP_GLYPHS_URL` | OpenFreeMap fonts |
| `VITE_MAP_SATELLITE_TILES` | EOX s2cloudless-2024 (3857) |
| `VITE_MAP_SATELLITE_MAXZOOM` | `15` |
| `VITE_MAP_TERRAIN_TILES` | three OpenTopoMap hosts, comma-separated |

Examples are in `frontend/.env.example` (commented out).

## How the basemaps are assembled

1. The map starts with a local style: background, the satellite and terrain raster layers (hidden), and the
   parcel/edit layers.
2. On load, the OpenFreeMap style JSON is fetched and its layers are inserted: fills/lines for the street map
   *below* the satellite layer, and roads/boundaries/labels *above* the imagery but *below* the parcel. Failure
   to fetch it shows a banner and leaves satellite/terrain usable.
3. Switching mode only toggles `visibility` on existing layers. The map, its sources and the parcel data are
   never recreated (tested: one map instance, parcel GeoJSON byte-identical after four switches; verified live:
   one canvas, WKT unchanged).

The parcel is always drawn on top (white halo + amber outline + 18 % green fill), so it is visible in every mode.

## Tile failures

A tile error for the active mode shows "… tiles could not be loaded" over the map; the form, the info panel and
registration keep working (tested). If WebGL is not available the map area says so and the WKT workflow still
works.
