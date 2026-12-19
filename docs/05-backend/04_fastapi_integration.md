# FastAPI integration and API flow

The core API calls exactly one engine endpoint: **`POST {KSHETRAPAL_ENGINE_BASE_URL}/api/v1/assessment/farm`**
(Phase 5). Python stays responsible for indicators, model predictions and explanations; Java contains no
ML or indicator logic.

## Request sent to the engine

| Engine field | Source |
|---|---|
| `parcel_id` | registered parcel |
| `boundary_wkt` | the registered boundary (MULTIPOLYGON, always sent) |
| `crs_epsg` | `4326` |
| `declared_area_ha` | parcel's `recordedAreaHa` (omitted if null) |
| `soil_type` | parcel's soil type (omitted if null) |
| `loan_terms.loan_amount_inr` / `loan_to_sof_ratio` / `scale_of_finance_inr_ha` / `financed_crop` / `financed_season` | the loan application (season defaults to `RABI_2023_24`) |
| `store_result` | `false`: the Java database is the durable store |

Because the boundary is always sent, the engine computes `loan_amount_per_ha` with the **geodesic area**
of the registered boundary (Phase 5 area-basis rule). Model input definitions are unchanged; the backend
does not translate, rename or derive model features.

Timeouts: `KSHETRAPAL_ENGINE_CONNECT_TIMEOUT` (default 2 s) and `KSHETRAPAL_ENGINE_READ_TIMEOUT` (default 30 s).
Responses larger than `kshetrapal.assessment-engine.max-response-bytes` (5 MiB) are rejected. Redirects are
not followed. HTTP/1.1 is used.

## How engine responses are handled

| Engine response | Backend result | Stored? |
|---|---|---|
| 200, `status=completed`, valid prediction + explanation | 201, `status=COMPLETED`, `risk` populated | yes |
| 200, `status=partially_available` (no prediction) | 201, `status=PARTIALLY_AVAILABLE`, `risk=null`, `errorCode` | yes |
| 404 / 422 with `status=failed` (e.g. `PARCEL_NOT_FOUND`, `INVALID_GEOMETRY`, `INVALID_INDICATOR_INPUT`) | 201, `status=FAILED`, `risk=null`, `errorCode` | yes (a failed assessment is a real, auditable outcome; it can never carry a decision) |
| 422 FastAPI validation error (`detail` list, no assessment) | 422 `ENGINE_REJECTED_REQUEST` with the field messages | no |
| any 5xx (incl. `PROVIDER_ERROR` 503, `INTERNAL_ERROR` 500) | 502 `ENGINE_ERROR` | no |
| connection refused / unknown host / connect timeout | 503 `ENGINE_UNAVAILABLE` | no |
| no response within read timeout | 504 `ENGINE_TIMEOUT` | no |
| non-JSON, unknown status, status/HTTP mismatch, missing disclaimers, inconsistent score, partial/failed carrying a score or explanation, oversized body | 502 `ENGINE_INVALID_RESPONSE` | no |

Every non-stored outcome writes one `ASSESSMENT_ENGINE_FAILURE` audit event.

### Validation of a completed response (`EngineResponseParser`)

* `predicted_high_risk_probability` is a number in [0, 1];
* `risk_score` is an integer in [0, 100] and equals `probability × 100` rounded (tolerance 0.5, because
  Python rounds half to even);
* `risk_band` ∈ {Low, Medium, High}; `model_version` present;
* `explainability.reason_codes` is a non-empty array and `explainability.shap_values` an object;
* `error` is null; `disclaimers` is a non-empty object; `assessment_id` is 32 hex characters.

The backend does **not** re-derive the band from the score or recompute anything: these checks only
detect a corrupted or mismatched response, which is then refused rather than stored.

### Never manufacturing a score

* The parser rejects a `partially_available` or `failed` response that contains `risk_prediction` or
  `explainability`.
* Risk columns are written only from a validated completed response.
* The database refuses a score on a non-completed row (`ck_assessments_score_only_when_completed`).
* The API's `risk` object is built only for COMPLETED rows; otherwise it is `null`.

### What the API returns

`result` contains the engine response as stored, minus three engine bookkeeping fields (`assessment_id`,
`storage`, `processing_ms`); everything else (indicators, prediction, SHAP contributors, reason codes,
provenance, missing and imputed values, issues, limitations, disclaimers) is passed through. `disclaimers`
is also surfaced at the top level, together with `usesSyntheticData`, `decisionSupportOnly: true` and a
notice that Kshetrapal does not approve or reject loans.

## Contract fixtures

`src/test/resources/engine-fixtures/` holds six bodies captured from the real Phase 5 engine
(completed, two partial, two failed, one FastAPI validation error). Parser, client and integration tests
use them, so a change to the engine contract shows up as a failing Java test.

## End-to-end check

See [05_environment_and_local_setup.md](05_environment_and_local_setup.md) to run PostGIS, the engine and
the core API together.
