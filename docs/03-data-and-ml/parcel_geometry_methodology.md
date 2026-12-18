# Parcel Geometry Methodology (SARJAN 2.0 Phase 4)

Code: `app/indicators/geometry.py` (Shapely 2.2 and pyproj 3.8). Endpoint: `POST /api/v1/indicators/geometry/validate`.

## Input

- A WKT `POLYGON` or `MULTIPOLYGON` in **longitude latitude** order, with `crs_epsg` defaulting to **4326**.
- Any projected or geographic EPSG code can be given. The geometry is transformed to EPSG:4326 with `pyproj.Transformer(always_xy=True)`.
- The Phase 2 format is a closed 5-point rotated rectangle, `POLYGON((lon lat, …))`, in EPSG:4326 (`parcels.boundary_wkt`).

## Validation (rejected, never repaired)

| Check | Message example |
|---|---|
| Empty or too long (more than 200,000 characters) | "Parcel boundary WKT is empty" |
| Malformed WKT | "Malformed WKT: IllegalArgumentException: Points of LinearRing do not form a closed linestring" |
| Wrong type | "Parcel boundary must be a POLYGON or MULTIPOLYGON, got POINT" |
| Empty geometry | "Parcel geometry is empty" |
| Unknown CRS | "Unknown or unsupported CRS EPSG:999999" |
| Coordinates out of range (lon ±180, lat ±90), before and after transformation | "Latitude out of range … coordinates may be in latitude, longitude order" |
| Invalid topology (`shapely.is_valid`) | "Invalid polygon geometry: Self-intersection[75.0005 30.0005]" |
| Spans more than 1° | "Parcel spans more than 1 degree; not a plausible farm parcel" |
| Area outside `PARCEL_MIN_AREA_HA`–`PARCEL_MAX_AREA_HA` (0.01–100 ha) | "Unrealistic parcel area 0.0001 ha (minimum 0.01 ha)" |

Warnings, which do not reject the geometry:
- Z values were dropped.
- The geometry was transformed from a non-WGS84 geographic CRS.
- The centroid lies outside the approximate bounding box of India.
- The geodesic and UTM areas differ by more than 1%.
- The calculated area differs from a declared area by more than 10%.

## Area: never from degrees

1. **Primary: geodesic area** on the WGS84 ellipsoid, using `pyproj.Geod.geometry_area_perimeter`. Rings are first normalised to counter-clockwise shells and clockwise holes with `shapely.orient_polygons`. pyproj sums signed ring areas, so without this step a hole drawn in the same direction as its shell would be **added** to the area; a test covers this.
2. **Cross-check: planar area in the parcel's UTM zone** (EPSG 326xx/327xx, chosen from the centroid). For parcel-sized polygons the two agree within the UTM scale factor (about 0.04–0.1%).

Known-geometry checks from the tests:

| Geometry | Expected | Result |
|---|---|---|
| 100 m × 100 m square in UTM 43N | UTM area 1.000000 ha; geodesic ≈ 1/0.9996² ha | 1.000000 ha UTM; 1.0008 ha geodesic |
| 0.001° × 0.001° square at 30.95° N | ≈ 1.06 ha (not 1e-6 "square degrees") | 1.0594 ha |
| Shell with a hole covering 25% of it | 0.75 × shell area | matches within 0.1% |
| Clockwise vs counter-clockwise ring | same area | identical |
| Synthetic pilot parcels (5,000) | `farm_area_ha` | geodesic area is 0.46% smaller (range 0.30–0.66%) |

The last row reflects a Phase 2 shortcut: the generator converted metres to degrees with a constant 111,320 m/degree. The engine reports the correct geodesic area. Since Phase 5, `loan_amount_per_ha` for these provider parcels uses the recorded `farm_area_ha` (the training definition), so the model feature is unchanged; the geodesic area is still reported and is used for caller-supplied boundaries. Both are returned in `parcel_area`.

## Centroid

The centroid is the planar centroid in the UTM zone, transformed back to longitude/latitude. It is used for market and road distances.

## Response

`valid`, `geometry_type`, `area_ha`, `area_method`, `utm_cross_check {epsg, area_ha}`, `perimeter_m`, `centroid {lon, lat}`, `bounds_wgs84`, `vertex_count`, `crs {input, input_epsg, output_epsg: 4326, transformed_to_wgs84, axis_order}`, `errors`, `warnings`, `wkt_wgs84`.

The validate endpoint returns HTTP 200 with `valid: false` and messages for a bad geometry. `/indicators/calculate` returns HTTP 422 for one.
