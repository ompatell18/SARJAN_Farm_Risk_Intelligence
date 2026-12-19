# 03 · Tile licensing and attribution

Checked on 2026-12-18 against the providers' published terms. Re-check before any production or commercial use.

| Source | Licence / terms | Cost | Attribution shown in the app |
|---|---|---|---|
| **OpenFreeMap** (street, hybrid labels) | Free public instance, no registration, no key, no published request limit. Data: OpenStreetMap, ODbL; OpenMapTiles schema. | Free | "OpenFreeMap © OpenStreetMap contributors" (+ MapLibre's own "© OpenMapTiles Data from OpenStreetMap") |
| **EOX Sentinel-2 cloudless 2024** (satellite, hybrid) | **CC BY-NC-SA 4.0: non-commercial use only.** Contains modified Copernicus Sentinel data. | Free for non-commercial use | "Sentinel-2 cloudless 2024 by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2024), CC BY-NC-SA 4.0" |
| **OpenTopoMap** (terrain) | Map style CC BY-SA; data © OpenStreetMap contributors, SRTM. Volunteer-run tile servers under a fair-use policy (not for heavy traffic). | Free | "© OpenStreetMap contributors, SRTM \| map style © OpenTopoMap (CC BY-SA)" |
| MapLibre GL JS 6.22.0 | BSD-3-Clause | Free | (library licence, no on-map credit required) |

Attribution is shown twice: in MapLibre's attribution control on the map, and as a line under the map naming the
active mode, its real source and any limitation (for satellite: "10 m … small-parcel edges may be blurred …
Non-commercial licence").

## Consequences for Kshetrapal

* The current setup suits **development, demonstration and pilot evaluation**. The satellite layer's
  non-commercial licence means it must be replaced or licensed before commercial lending use. Options:
  * EOX **s2cloudless 2016** (`s2cloudless_3857`), CC BY 4.0, which allows commercial use, but the imagery is
    older;
  * a commercial EOX licence for current mosaics;
  * a self-hosted mosaic built from Copernicus Sentinel-2 data (free and open);
  * a licensed high-resolution provider, which is a paid service and was therefore out of scope.
* OpenTopoMap's fair-use policy is not meant for production traffic; self-host or replace it at scale.

## Considered and rejected

| Source | Why not used |
|---|---|
| Esri World Imagery | Now requires an ArcGIS developer account and access token; terms restrict use outside ArcGIS products. |
| Google / Bing / Mapbox satellite | Billing account and API key required (paid service, secret in frontend). |
| Plain OSM raster tiles (`tile.openstreetmap.org`) | Usage policy discourages application use; vector OpenFreeMap is better suited. |

## Honesty note on "satellite"

The Satellite mode is real satellite imagery (Sentinel-2), not a styled map. Its resolution is **10 m per pixel**:
fields, roads and canals are visible, but boundaries of small parcels (≈ 1 ha is 100 m × 100 m, i.e. about
10 × 10 pixels) cannot be traced precisely from it. Beyond zoom 15 the image is enlarged, not sharper. The
app says this next to the layer. It is a context layer, not survey-grade imagery.
