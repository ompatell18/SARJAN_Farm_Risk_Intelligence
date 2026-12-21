# FRS — Kshetrapal Farm Risk Intelligence

Each requirement is **Input → Processing → Output**, named by the code that implements it.

## FR-01 — Register a parcel
- **Input:** `POST /api/v1/parcels` with `parcel_id`, GeoJSON `boundary` (MultiPolygon, EPSG:4326), optional `recorded_area_ha`, state/district/village, `soil_type`.
- **Processing:** `ParcelController.register` → geometry validated against `kshetrapal.geometry` (min/max area, max vertices, WKT length) → geodesic area `ST_Area(::geography)/10000` → insert into `parcels` (UNIQUE `parcel_id`) → audit event `PARCEL_REGISTERED`.
- **Output:** `201 ParcelResponse` with `geodesic_area_ha`, centroid, timestamps.
- **Edge cases handled:** invalid/empty MultiPolygon (`ck_parcels_boundary_valid`), area outside `[0.01, 100]` ha, duplicate `parcel_id`, bad `soil_type` enum.
- **Known gaps:** parcel boundary cannot be deleted (ON DELETE RESTRICT across the chain); no multi-parcel upload.

## FR-02 — Create assessment
- **Input:** `POST /api/v1/assessments` with `parcel_id`, loan terms (`loan_amount_inr`, `scale_of_finance_inr_ha` *or* `loan_to_sof_ratio`, `financed_crop`, `financed_season`), required header `Idempotency-Key`.
- **Processing:** `AssessmentController.create` → reads parcel → calls engine `POST /api/v1/assessment/farm` (connect 2 s, read 30 s) → stores entire engine response in `assessments.engine_response` → if `COMPLETED`, records `risk_probability`, `risk_score` (0–100), `risk_band` (`Low/Medium/High`), `model_version`; else `PARTIALLY_AVAILABLE`/`FAILED` with `error_code` → audit `ASSESSMENT_CREATED` (or `ASSESSMENT_ENGINE_FAILURE`).
- **Output:** `201 AssessmentResponse` (or `200` on idempotent replay matched by `idempotency_key` + `request_fingerprint`).
- **Edge cases:** engine timeout → `ASSESSMENT_FAILED` + audit; mismatched idempotency key reused with different body → rejected; DB constraint guarantees a score exists **only if** `status=COMPLETED`.
- **Known gaps:** engine result repository is in-memory (`InMemoryResultRepository`) — not durable, not shared across engine replicas.

## FR-03 — Fetch a single assessment
- **Input:** `GET /api/v1/assessments/{assessmentId}`.
- **Processing:** `AssessmentController.get` → repository lookup; role-checked.
- **Output:** `AssessmentResponse` including raw `engine_response` for Analysis screen.
- **Edge cases:** 404 problem-detail JSON when id unknown; 403 when role lacks `VIEW_ASSESSMENT`.

## FR-04 — List assessments (paginated)
- **Input:** `GET /api/v1/assessments?page&size&status&risk_band&parcel_id&...`.
- **Processing:** page size capped at `kshetrapal.api.max-page-size: 100` (default 20).
- **Output:** `PageResponse<AssessmentSummary>`.
- **Edge cases:** oversized page → clamp; invalid filters → 400.

## FR-05 — Record officer decision
- **Input:** `POST /api/v1/assessments/{assessmentId}/decision` with `decision` ∈ `APPROVE|REJECT|REFER_FOR_REVIEW|REQUEST_MORE_INFORMATION`, non-empty `comments`, `is_override` + `override_reason` (required iff override).
- **Processing:** unique per assessment and per loan application (`uq_officer_decisions_*`); loan application moves to `DECISION_RECORDED`; audit `OFFICER_DECISION_RECORDED` with verified actor from JWT.
- **Output:** `201 DecisionResponse`.
- **Edge cases:** second decision on same assessment → 409; override flag without reason rejected by `ck_officer_decisions_override`.
- **Known gaps:** no amendment/withdrawal flow; one decision per assessment is final by design.

## FR-06 — Review decisions
- **Input:** `GET /api/v1/decisions?page&size&decision&is_override&...`.
- **Processing:** `DecisionReviewController.list`; `REVIEW_DECISIONS` role rule.
- **Output:** `PageResponse<DecisionResponse>`.

## FR-07 — Model info
- **Input:** `GET /api/v1/model-info`.
- **Processing:** `ModelInfoController` → engine `GET /api/v1/model/info`; returns version, feature columns, training metrics.
- **Output:** `ModelInfo` JSON.
- **Edge cases:** engine down → 503 problem-detail.

## FR-08 — Narrative generation
- **Input:** `POST /api/v1/narrative/{brief|draft-comment|override-coach|farmer-letter|report}` with assessment context.
- **Processing:** `NarrativeController` proxies to engine `/api/v1/narrative/...` → OpenAI call gated by `settings.narrative_enabled` and `OPENAI_API_KEY`; cached (`narrative_cache_size`).
- **Output:** `NarrativeResponse` (text + metadata) or disabled state from `/narrative/health`.
- **Edge cases:** key missing / kill switch → `enabled=false` (no call made); OpenAI timeout bounded by `openai_request_timeout_s`.

## FR-09 — Audit trail
- **Input:** `GET /api/v1/audit-events?page&size&entity_type&entity_id&event_type&...` (ADMIN only).
- **Processing:** `AuditEventController.list`; events are append-only (DB trigger).
- **Output:** `PageResponse<AuditEventResponse>` (`event_type` ∈ `PARCEL_REGISTERED|ASSESSMENT_CREATED|ASSESSMENT_ENGINE_FAILURE|OFFICER_DECISION_RECORDED`).
- **Edge cases:** UPDATE/DELETE on `audit_events` raises SQL exception from trigger.

## FR-10 — Current user / role discovery
- **Input:** `GET /api/v1/me` (any authenticated token).
- **Processing:** `CurrentUserController` returns verified actor id + Kshetrapal realm roles.
- **Output:** `CurrentUserResponse { userId, roles[], tokenVerified }`.
- **Edge cases:** valid token with no Kshetrapal role → 200 with empty roles so UI can explain access-denied.

## FR-11 — Indicator calculation (engine)
- **Input:** `POST /api/v1/indicators/calculate` with parcel GeoJSON + season.
- **Processing:** `IndicatorEngine` runs synthetic + optional raster (NDVI) + vector (markets/roads) providers; results cached in `IndicatorStore`.
- **Output:** `IndicatorResponse` with indicator values, provider health, and `uses_synthetic_data` flag.
- **Edge cases:** raster coverage below `ndvi_min_pixel_coverage` or `ndvi_min_valid_acquisitions` → provider marked unavailable → synthetic fallback.

## FR-12 — Risk prediction (engine, internal)
- **Input:** `POST /api/v1/risk/predict` (and `/predict/batch`) with indicator vector.
- **Processing:** pre-trained artifact from `models/LATEST` → probability → score (0–100) → band via `RiskBands` → SHAP top-N above `explanation_min_abs_contribution`.
- **Output:** `RiskPredictionResponse` with `probability`, `score`, `band`, `contributions[]`, `model_version`.
- **Edge cases:** model not loaded → `/risk/health` reports not ready and endpoints return 503.
