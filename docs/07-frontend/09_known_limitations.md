# 09 · Known limitations and proposed backend changes

## Missing backend capabilities (documented, not worked around)

| Gap | Effect in Phase 8 | Proposed minimal backend change |
|---|---|---|
| No parcel list endpoint | Parcel picker and admin parcel management use lookup by ID plus parcel IDs seen in recent assessments | `GET /api/v1/parcels?parcelId=&districtName=&page=&size=` returning `PageResponse<ParcelSummary>` (parcelId, location, soilType, geodesicAreaHa, createdAt), newest first, all four roles; read-only |
| ~~No decision-status filter on `GET /assessments`~~ | **Resolved in Phase 9**: `hasDecision` and multi-value `status` filters; the queue and the officer dashboard show exact totals | — |
| No aggregate summary endpoint | Dashboard issues one `size=1` query per status/band to read exact totals | `GET /api/v1/assessments/summary` returning counts by status and band (same roles as `GET /assessments`) |
| No portfolio map, geographic analytics, drift monitoring or retraining APIs | Not offered; the model page states this | Future phases only, if specified |
| Assessment of a non-default season | The engine supports `RABI_2023_24` only; other seasons come back not assessable | Model/engine change in a later phase (not Phase 8) |

## Frontend limitations

* **Reload re-authenticates.** Tokens are memory-only by design, so a reload performs a silent Keycloak SSO
  round-trip (no password prompt while the SSO session is valid).
* **Re-assessment** of an existing application (`applicationId` in `POST /assessments`) is supported by the API but
  not exposed in the UI yet; every wizard run creates a new loan application.
* **No boundary map.** Parcels are shown as WKT plus computed area/centroid; a map view would need a free tile
  source decision (e.g. OpenStreetMap with attribution) in a later phase.
* **Comparison** covers two assessments and the union of their top SHAP contributors (not all 59 encoded features).
* **WKT checks** in the browser are deliberately shallow (shape, closure, ranges, swapped-axis warning); ring
  validity, self-intersection, area and vertex limits are only checked by the API.
* **Bundle size** (Phase 9): screens are code-split per route; the initial chunk is ~433 kB (135 kB gzip), most of it
  React, React Router, TanStack Query and keycloak-js.
* Dates and currency use the `en-IN` locale; no translations.
* Accessibility follows WCAG practices (labels, focus outlines, contrast-checked tokens, keyboard-operable controls,
  skip link) but has not had a formal audit with assistive technology.
* All data shown is synthetic demonstration data; the UI says so on every assessment and in the top bar.

## Observed during Phase 8 verification (not changed)

* *(Fixed in Phase 9: anchored patterns for coordinates, amount and JWTs.)* `AssessmentApiIT.logsContainNoLoanAmountsCoordinatesOrParcelIds` could fail by coincidence: it bans the substring
  `30.90` from logs, and a log timestamp such as `11:23:30.905Z` contains it. A rerun passes. Suggested fix (Java
  test only): match coordinates with word boundaries or use less common test coordinates.
* Live verification needed a person to type the dev password (the agent may not read it). After that sign-in, the whole
  Loan Officer workflow passed live (see 08_testing.md). Only the Loan Officer role was checked live in Phase 8. *(Phase 9: all four roles verified live
  at the API level; see docs/09-integration/04_four_role_verification.md.)*
* *(Fixed in Phase 9.)* At narrow widths (about 800 px) the header username could wrap onto two lines ("dev-" / "officer"). This is cosmetic;
  a possible fix is `whitespace-nowrap` on the username in `AppShell`.
* In a scaled-down screenshot, a small minus sign can be hard to see (for example the NDVI trend "-0.022"). The page
  text itself is correct.
