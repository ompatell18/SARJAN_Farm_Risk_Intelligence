# Core API endpoints (v1)

Base URL: `http://127.0.0.1:8080`. JSON in and out. **Since Phase 7 every endpoint needs `Authorization: Bearer <Keycloak access token>`; roles per [the authorization matrix](../06-security/04_authorization_matrix.md). New endpoints (`/decisions`, `/audit-events`, `/model-info`, `/me`) are described in [06-security/07](../06-security/07_api_authentication_examples.md).**
Every response carries `X-Request-Id` (a caller-supplied id matching `[A-Za-z0-9-]{1,64}` is kept,
otherwise one is generated).

Errors are RFC 9457 problem documents (`application/problem+json`):

```json
{ "type": "about:blank", "title": "Bad Request", "status": 400, "detail": "Request validation failed",
  "code": "VALIDATION_FAILED", "requestId": "4f1c…", "errors": ["loanTerms.loanAmountInr: must be greater than 0"] }
```

They never contain stack traces, SQL, exception class names, hostnames or credentials.

| Method | Path | Success | Purpose |
|---|---|---|---|
| POST | `/api/v1/parcels` | 201 | register a parcel with validated geometry |
| GET | `/api/v1/parcels/{parcelId}` | 200 | fetch a parcel |
| POST | `/api/v1/assessments` | 201 / 200 replay | run the engine and store the assessment |
| GET | `/api/v1/assessments/{assessmentId}` | 200 | stored assessment with full engine result |
| GET | `/api/v1/assessments` | 200 | paginated, filtered list |
| POST | `/api/v1/assessments/{assessmentId}/decision` | 201 | record a human officer's decision |
| GET | `/actuator/health` | 200 | liveness (no details) |

---

## POST /api/v1/parcels

```json
{
  "parcelId": "SYN-PB-LDH-000001",
  "boundaryWkt": "POLYGON((75.8000 30.9000, 75.8010 30.9000, 75.8010 30.9010, 75.8000 30.9010, 75.8000 30.9000))",
  "recordedAreaHa": 1.1,
  "stateName": "Punjab", "districtName": "Ludhiana", "villageName": "Synthetic Village",
  "soilType": "ALLUVIAL"
}
```

* `boundaryWkt`: POLYGON or MULTIPOLYGON, **EPSG:4326, longitude latitude order**, 2D. Stored as MULTIPOLYGON.
* Validation (rejected with 422 `INVALID_GEOMETRY`, never repaired): parseable WKT, polygonal type,
  non-empty, no Z, coordinates in lon/lat range, at most 10 000 vertices, valid topology (JTS and PostGIS
  must both agree), extent ≤ 1°, geodesic area 0.01–100 ha (same limits as the engine).
* `parcelId`: `[A-Za-z0-9._:-]{1,64}`, immutable; registering an existing id → 409 `PARCEL_ALREADY_EXISTS`.
* `soilType` ∈ ALLUVIAL, BLACK_COTTON, RED_LATERITE, ARID_SANDY.

201 response:

```json
{
  "parcelId": "SYN-PB-LDH-000001", "crs": "EPSG:4326",
  "boundaryWkt": "MULTIPOLYGON (((75.8 30.9, 75.801 30.9, 75.801 30.901, 75.8 30.901, 75.8 30.9)))",
  "centroid": { "lon": 75.8005, "lat": 30.9005 },
  "geodesicAreaHa": 1.0589, "recordedAreaHa": 1.1,
  "location": { "stateName": "Punjab", "districtName": "Ludhiana", "villageName": "Synthetic Village" },
  "soilType": "ALLUVIAL", "createdAt": "2026-12-17T10:15:30.123Z", "updatedAt": "2026-12-17T10:15:30.123Z"
}
```

## POST /api/v1/assessments

New loan application:

```json
{ "parcelId": "SYN-PB-LDH-000001",
  "loanTerms": { "loanAmountInr": 55000, "loanToSofRatio": 1.1, "financedCrop": "WHEAT", "financedSeason": "RABI_2023_24" } }
```

Re-assessment of an existing application (uses the stored terms):

```json
{ "parcelId": "SYN-PB-LDH-000001", "applicationId": "8d7c0f8e-3b0a-4f43-9a55-0c4e2f6e1d11" }
```

* Exactly one of `loanTerms` / `applicationId`.
* `loanTerms`: `loanAmountInr` > 0 (required); `loanToSofRatio` (0, 5] and/or `scaleOfFinanceInrHa` > 0;
  `financedCrop` a financed crop (not FALLOW); `financedSeason` like `RABI_2023_24` (default). The model
  supports only `RABI_2023_24`; the engine rejects other seasons, which the backend returns as 422
  `ENGINE_REJECTED_REQUEST`.
* Optional header `Idempotency-Key` (8–128 chars `[A-Za-z0-9._:-]`): same key + same body → 200 with the
  stored assessment, no engine call; same key + different body → 409 `IDEMPOTENCY_KEY_REUSED`.

201 response (completed; `result` abridged):

```json
{
  "assessmentId": "0b6f5c4e-…", "applicationId": "8d7c0f8e-…", "parcelId": "SYN-PB-LDH-000001",
  "status": "COMPLETED", "errorCode": null,
  "risk": { "probability": 0.059951, "score": 6, "band": "Low", "modelVersion": "3.0.0-xgboost-f101f302" },
  "usesSyntheticData": true,
  "decisionSupportOnly": true,
  "notice": "Decision-support information only. Kshetrapal does not approve or reject loans; …",
  "disclaimers": { "…": "engine disclaimers, unchanged" },
  "officerDecision": null,
  "createdAt": "2026-12-17T10:16:02.481Z",
  "result": {
    "status": "completed", "assessment_version": "5.0.0", "parcel": { … }, "loan_terms": { … },
    "agricultural_indicators": { … }, "model_input_validation": { … },
    "risk_prediction": { "predicted_high_risk_probability": 0.059951, "risk_score": 6, "risk_band": "Low", … },
    "explainability": { "top_risk_increasing_contributors": [ … ], "top_protective_contributors": [ … ],
                        "reason_codes": [ … ], "shap_values": { … }, … },
    "data_provenance": { … }, "issues": [ … ], "limitations": [ … ], "disclaimers": { … }
  }
}
```

Partial (`status: "PARTIALLY_AVAILABLE"`) and engine-reported failure (`status: "FAILED"`) are also 201,
with `risk: null`, an `errorCode` from the engine and the engine's explanation in `result`.

Errors: 400 validation / bad idempotency key, 404 `PARCEL_NOT_FOUND` / `APPLICATION_NOT_FOUND`,
409 `APPLICATION_PARCEL_MISMATCH` / `DECISION_ALREADY_RECORDED` / `IDEMPOTENCY_KEY_REUSED`,
422 `ENGINE_REJECTED_REQUEST`, 502 `ENGINE_ERROR` / `ENGINE_INVALID_RESPONSE`, 503 `ENGINE_UNAVAILABLE`,
504 `ENGINE_TIMEOUT`. For 422/502/503/504 **nothing is stored** except an audit event.

## GET /api/v1/assessments/{assessmentId}

Same body as the create response, with `officerDecision` filled in once a decision is recorded. 404
`ASSESSMENT_NOT_FOUND`; 400 if the id is not a UUID.

## GET /api/v1/assessments

Query parameters (all optional): `parcelId`, `status` (COMPLETED | PARTIALLY_AVAILABLE | FAILED; Phase 9: one value
or several, comma-separated or repeated, e.g. `status=COMPLETED,PARTIALLY_AVAILABLE`), `hasDecision` (Phase 9:
`true` = an officer decision is recorded, `false` = none yet), `riskBand` (Low | Medium | High), `modelVersion`, `applicationId`, `from` / `to` (ISO-8601 instants,
`from` inclusive, `to` exclusive), `page` (0-based, default 0), `size` (default 20, **max 100**; larger → 400
`INVALID_PAGINATION`). Sorted newest first.

```json
{ "items": [ { "assessmentId": "…", "applicationId": "…", "parcelId": "…", "status": "COMPLETED",
               "errorCode": null, "risk": { "probability": 0.059951, "score": 6, "band": "Low", "modelVersion": "…" },
               "usesSyntheticData": true, "hasOfficerDecision": false, "createdAt": "…" } ],
  "page": 0, "size": 20, "totalElements": 1, "totalPages": 1 }
```

## POST /api/v1/assessments/{assessmentId}/decision

```json
{ "officerId": "officer.a", "decision": "REJECT", "comments": "Title dispute found during field visit",
  "overrideReason": "Unresolved land title dispute" }
```

* `decision` ∈ APPROVE, REJECT, REFER_FOR_REVIEW, REQUEST_MORE_INFORMATION. Kshetrapal never fills this in.
* **Override** = APPROVE on a High-risk assessment, REJECT on a Low-risk assessment, or APPROVE/REJECT on a
  partially available assessment (no score). Overrides need `overrideReason` (422 `OVERRIDE_REASON_REQUIRED`).
* One decision per assessment and per loan application (409 `DECISION_ALREADY_RECORDED`). FAILED
  assessments cannot carry a decision (409 `ASSESSMENT_NOT_DECIDABLE`).
* The officer is the authenticated user (token `sub`, `officerVerified: true`). `officerId` is optional and deprecated; if it is not the caller's own `sub` or username, the request is refused with 403 `OFFICER_IDENTITY_MISMATCH`. Responses also carry `officerUsername` and `officerRoles`.

201 response:

```json
{ "decisionId": "…", "assessmentId": "…", "decision": "REJECT", "override": true,
  "overrideReason": "Unresolved land title dispute", "comments": "Title dispute found during field visit",
  "officerId": "officer.a", "officerVerified": false, "decidedAt": "…" }
```
