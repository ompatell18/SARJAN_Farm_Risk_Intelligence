# 04 · Boundary input formats

Two input methods, switchable at any time; both end in the same WKT field, which is what the API receives.

## A · Coordinates (WKT)

* `POLYGON((lon lat, lon lat, …, first point repeated))`, optional holes as further rings.
* `MULTIPOLYGON(((…)), ((…)))` for parcels in several parts.
* EPSG:4326 (WGS 84), **longitude first**. Case-insensitive; extra spaces and line breaks are fine.
* Up to 200,000 characters and 10,000 vertices (the API's limits).

Behaviour:

* Parsed on every change; a valid boundary is drawn and the map fits to it.
* The text is **kept exactly as typed** and sent unchanged (the regression test sends WKT with leading spaces and
  asserts the request body).
* Errors are shown under the field in plain language. Examples:
  * `Ring 1 is not closed: the first and last points must be the same.`
  * `needs at least 4 points`
  * `Expected "longitude latitude" pairs …`
  * `unbalanced parentheses`
  * `outside longitude range`
* Values that look like `latitude longitude` give a warning. Nothing is swapped automatically.

## B · Draw on the map

| Action | How |
|---|---|
| Start | "Start drawing", then click the map for each corner |
| Finish | click the first corner, double-click, press **Enter**, or "Finish shape" (≥ 3 corners) |
| Undo last corner / cancel | "Undo corner" / **Escape** or "Cancel" |
| Move a corner | drag it (mouse or touch) |
| Add a corner | click the small mid-point handle on an edge |
| Delete a corner | click it (turns red), then "Delete corner" or **Delete/Backspace**; refused below 3 corners |
| Second part (MultiPolygon) | "Add another part", then draw it |
| Delete a part | select any corner of that part, then "Delete part" (shown when there are 2+ parts) |
| Clear and redraw | "Clear and redraw" |

The WKT field is filled from the drawing (7 decimals) and stays editable; editing it reloads the drawing.
Double-click zoom is disabled only while a shape is being drawn.

## Existing parcels

"Find parcel" loads a registered parcel via `GET /api/v1/parcels/{id}` and shows it **read-only** (no handles).
"Use as new boundary" copies its geometry and location into a *new* registration with an **empty** ID. There is
no update endpoint, and a duplicate ID is refused by the API (409), so a stored boundary can never be silently
overwritten.
