# Third-party map tiles — privacy and licensing notes

The frontend fetches map tiles directly from the end user's browser to third-party CDNs. These requests
do **not** flow through the Kshetrapal backend, so the third parties see the end user's IP, user-agent, and
a `Referer` header pointing at the Kshetrapal origin.

## What is sent to whom

| Layer | Host (default) | What they learn |
|---|---|---|
| Street (vector) | `tiles.openfreemap.org` | IP, UA, Referer, tile coordinates (≈ map extent + zoom) |
| Satellite / Hybrid | `tiles.maps.eox.at` | same |
| Terrain | `*.tile.opentopomap.org` | same |
| 3D DEM (elevation) | `s3.amazonaws.com/elevation-tiles-prod` | same |
| Glyphs (fonts) | `tiles.openfreemap.org` | IP, UA, Referer |

Tile coordinates reveal **where the user is panning on the map**, including the parcel they are
inspecting (not its id, but its location on Earth). For agricultural parcels this is roughly public
information (visible on any satellite map), but for a lending workflow it also signals which parcels
Kshetrapal officers are currently reviewing.

## Risk level

- **Low for parcel coordinates** — the same imagery is publicly available on any mapping site.
- **Low-to-medium for officer workflow** — repeated tile requests to a third-party CDN from a Kshetrapal
  session reveal which farms the officer looked at (what location, when). An attacker who can
  correlate CDN logs could profile officer activity.
- **None for credentials or tokens** — no API keys, no bearer tokens, no Kshetrapal user identifiers are
  sent in tile requests.

## Mitigations

Each basemap URL in `frontend/src/components/map/basemaps.ts` can be overridden with a `VITE_MAP_*`
environment variable at build time. To eliminate third-party exposure entirely:

1. **Self-host tiles.** Run [TileServer GL](https://tileserver.readthedocs.io/) or Martin with
   OpenStreetMap PBF for street + hybrid, a Sentinel-2 mosaic for satellite, and the
   [AWS Terrain Tiles mirror](https://registry.opendata.aws/terrain-tiles/) copied into an S3 bucket
   you control for the 3D DEM.
2. **Set `VITE_MAP_VECTOR_STYLE_URL`, `VITE_MAP_SATELLITE_TILES`, `VITE_MAP_TERRAIN_TILES`,
   `VITE_MAP_DEM_TILES`, `VITE_MAP_GLYPHS_URL`** to the self-hosted URLs. Attribution strings in
   `basemaps.ts` still apply.
3. **Alternatively, reverse-proxy the third-party tiles** through the Kshetrapal edge (Kong) so the end
   user's browser never connects to the third-party CDN directly. This strips the CDN of IP data but
   does not change the licensing terms of the underlying imagery.

## Licensing

See [`docs/10-gis-parcel-management/03_tile_licensing_and_attribution.md`](../10-gis-parcel-management/03_tile_licensing_and_attribution.md).
Note that the EOX Sentinel-2 mosaic is **CC BY-NC-SA 4.0 (non-commercial)** — for any commercial
production deployment, swap to a commercial satellite tile provider (Mapbox Satellite, Maxar, Planet,
etc.) or self-host from an appropriately licensed Sentinel-2 mosaic.

## Decision

For dev, pilot and internal UAT: third-party CDNs are acceptable. Before external production launch,
re-visit mitigation 1 or 3 above and record the decision in the production checklist
([`08_limitations_and_production_checklist.md`](08_limitations_and_production_checklist.md)).
