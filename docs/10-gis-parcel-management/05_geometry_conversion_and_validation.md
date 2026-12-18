# 05 · Geometry conversion and validation

## Conversion

* **WKT → GeoJSON** (`parseWkt`): strict nested-parenthesis parser. `POLYGON` → `Polygon`,
  `MULTIPOLYGON` → `MultiPolygon`; coordinates stay `[lon, lat]`. Other types (POINT, LINESTRING, …) are refused.
* **GeoJSON → WKT** (`toWkt`): used only when the shape was edited on the map; 7 decimals, no trailing zeros.
  Round-trip tested for polygon, multipolygon and polygon-with-hole.
* The API stores every boundary as `MULTIPOLYGON` and returns that WKT; after registration the map shows the
  stored geometry, not the draft.

## Two layers of validation

| Check | Browser preview (`reviewGeometry`) | API (`GeometryValidator`, JTS + PostGIS): **authoritative** |
|---|---|---|
| Polygon / MultiPolygon only | ✔ | ✔ |
| Non-empty, rings closed, ≥ 3 distinct corners | ✔ | ✔ |
| Self-intersection | ✔ O(n²), skipped above 2,000 vertices; reports the crossing point | ✔ `IsValidOp`, all topology rules |
| ≤ 10,000 vertices, ≤ 200,000 characters | ✔ | ✔ |
| Span ≤ 1° | ✔ | ✔ |
| Area 0.01 – 100 ha | ✔ (spherical estimate) | ✔ geodesic (`ST_Area(geography)`) |
| Holes inside shell, parts not overlapping, etc. | ✘ (left to the API) | ✔ |

The preview never blocks submission on its own: the request still goes to the API, whose messages are shown
verbatim. Verified live: a bow-tie boundary was flagged by the browser at **75.7315 30.96125**, and the API
rejected it with 422 `Self-intersection near (75.731500 30.961250)`, the same point.

## Accuracy of the browser estimates (measured)

Spherical excess formula, R = 6,378,137 m, compared with PostGIS `ST_Area(geography)` on the local stack:

| Synthetic boundary | Browser estimate | PostGIS | Difference |
|---|---|---|---|
| Test square near Ludhiana (unit test) | within 1 % (asserted) | 7.9494 ha | < 1 % |
| SYN-PB-LDH-000002 shape (unit test) | within 1 % (asserted) | 0.8752 ha | < 1 % |
| SYN-GIS-DEMO-0001 (live) | ≈ 6.3914 ha | 6.3712 ha | +0.32 % |

The estimate is therefore labelled "≈ … (browser estimate)" and is replaced by the API value once stored.
The centroid preview is an area-weighted planar centroid; after registration the API's PostGIS centroid is shown.

## Rendering edge case fixed during live testing

MapLibre's GeoJSON tiler drops polygon rings whose signed area is about zero. A symmetric bow-tie is one, because its two lobes cancel. The
outline is therefore drawn from the rings as **lines** (a separate `parcel-rings` source), so even such an invalid
shape stays visible for correction. This is covered by a test.
