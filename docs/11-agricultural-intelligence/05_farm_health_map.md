# 05 · Farm health map

## What this section is — and is not

The Farm Health Map is a **parcel-level choropleth** on top of the real basemap, plus a per-season strip of
NDVI small-multiples of the same polygon.

It is **not**:

* a pixel-level satellite heatmap (Kshetrapal has no Sentinel-2 raster access — NDVI and the other indicators are
  measured per parcel per season by the engine);
* a predicted heatmap (no spatial interpolation is performed);
* a product of a paid API or a new data source.

This decision is captured as D1a in [00 · Inspection & plan](00_inspection_and_plan.md) and was the option
the user chose.

## What the UI shows

* A real basemap (satellite / terrain / street, from the existing `BasemapPicker`).
* The parcel polygon drawn on top.
* The fill colour of the polygon changes based on the indicator the user picks from the layer selector:
  **Vegetation health (NDVI)**, **Drought exposure**, **Irrigation reliability**, **Water availability
  index**. Each layer uses its own threshold ladder, matching what the benchmark registry already defines.
* A **legend** below the map lists every threshold band in the ladder, with its colour; the band that the
  current observation falls into is highlighted.
* Below the legend, a **per-season NDVI strip** renders the same polygon five times (one per observed
  season), tinted by that season's mean NDVI, with the per-season value and source note ("Imputed",
  "N % cloud-masked", "Observation").
* An "Observation" line to the right of the layer selector shows the raw observed value, the unit and the
  band label (e.g. `0.38 · ≤ 0.40 moderate`).
* An honesty box at the top repeats:

> **How to read this:** this is a parcel-level colouring, not a pixel-level raster. Each indicator is measured
> per parcel per season by the Kshetrapal engine. No Sentinel-2 or other satellite image is being derived here;
> the basemap imagery is only context. Values marked *Not reported* are left in grey and are never estimated.

## How the colour is picked

For each layer, `FarmHealthMap.tsx` defines a `stops` array ordered low → high. The observed value picks the
first stop whose `max` it is `≤`. The `unknown` grey (`#cbd5e1`) is used when the value is `null` or not
finite.

Every stop in every layer corresponds to a boundary in the benchmark registry or to a well-known agronomic
range (NDVI 0.2 / 0.3 / 0.4 / 0.55 / 0.7); the comments in `FarmHealthMap.tsx` justify each boundary.

## Why the per-season strip is SVG small-multiples, not a time animation

NDVI is observed per parcel per season — not per pixel — so animating a heatmap would require inventing
intra-parcel spatial data. Instead, the strip shows the **same shape** per season, with the per-season tint.
This is honest about what we have, and it is also the fastest way to read seasonal variation at a glance
(all five shapes on screen at once).

## Changes to existing map code

`ParcelMap` (reused from Phase 10) gained two optional props:

* `fillColor` — override of the polygon fill colour.
* `fillOpacity` — override of the polygon fill opacity.

Both default to the Phase-10 values, so every caller that does not pass them (ParcelWorkspace included)
behaves exactly as before. The farm-health section is the only caller that passes them.

## Rendering safety

* `FarmHealthMap` reads `view.parcel.boundary_wkt`; if that is missing (older data, geometry deleted), it
  renders a "no parcel boundary available" notice instead of guessing a shape.
* `FarmHealthMap` reads the indicator value by key; if the engine did not return that value, the fill stays
  grey and the observation line reads *Not reported*.

## Test coverage

* Frontend component tests
  (`frontend/src/components/assessment/__tests__/AgriculturalIntelligence.test.tsx`) cover the legend, the
  illustrative chip and the honest wording.
* Vitest map tests (`src/pages/__tests__/gis.test.tsx`) continue to pass against the extended `ParcelMap`
  because the new props are optional; the fake-maplibre helper was extended with a `setPaintProperty` stub.
