# Requirements Traceability Matrix (RTM)

## Explainable Farm Credit & Risk Intelligence — Kshetrapal, Use Case 29

| Field | Value |
|---|---|
| Document ID | Kshetrapal-UC29-RTM |
| Version | 1.0 |
| Date | 17 December 2026 |
| Traces | Brief (UC29-FR-001 – 005, DOM-01 – 06) → SRS → FRS (FR-001 – FR-090) → code → database → tests |

---

## 1. How to read this matrix

* **Implementation** gives the class or file that carries the behaviour. Java paths are relative to
  `services/core-api/src/main/java/com/kshetrapal/coreapi/`, Python paths to `services/ai-geo-engine/`, and frontend
  paths to `frontend/src/`.
* **DB entity** gives the PostgreSQL table(s) from Flyway `V1__baseline_schema.sql` / `V2__authenticated_identity.sql`.
  "—" means the requirement touches no table.
* **Test case** names real tests in the repository:
  * Java: `Class.method` under `services/core-api/src/test/java/…`
  * Python: `file::test` under `services/ai-geo-engine/tests/`
  * Frontend: `file › "title"` under `frontend/src/`
  * `LIVE` refers to the Phase 9 live verification (`docs/09-integration/evidence/live_verification_20261217T123441Z.json`, 116/116).
* **Status**: ✅ Implemented · 🟡 Partial · ❌ Not implemented.
* No API, table or test name in this matrix is invented. Every one was checked in the repository on 17-Dec-2026.

---

## 2. Brief requirements → FRS

| Brief ID | Requirement (brief) | Done when (brief) | FRS IDs | Evidence | Result |
|---|---|---|---|---|---|
| UC29-FR-001 | Locate parcel by ID or map | Parcel found ≤ 2 s | FR-018, FR-020, FR-022 | LIVE: `GET /parcels/{id}` p95 36.6 ms | 🟡 ID met; map ❌ |
| UC29-FR-002 | Compute crop history, vigour, irrigation, drought risk, market access | Indicators for ≥ 95% of pilot parcels | FR-025 – FR-035 | `test_indicator_engine.py::test_synthetic_parcels_reproduce_training_features` (300/300 sample) | 🟡 Sample only |
| UC29-FR-003 | Compute risk score | AUC ≥ 0.75 on synthetic holdout | FR-037 – FR-053 | `models/3.0.0-xgboost-313e2c47/metrics.json`: 10-split mean 0.800 (σ 0.037); fixed-seed test 0.751 | ✅ Target met |
| UC29-FR-004 | Provide top contributing reasons | Reasons for 100% of scores | FR-055 – FR-058 | `test_explainability.py::test_every_prediction_has_supported_reasons`; `EngineResponseParserTest.completedWithoutExplanationOrModelVersionIsRejected` | ✅ |
| UC29-FR-005 | Record officer decision and override reason | Overrides require reason | FR-066 – FR-071 | `DecisionRulesTest.overrideRules`; `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly` | ✅ |

| Brief module | FRS IDs | Result |
|---|---|---|
| DOM-01 Parcel Registry (lookup by ID/map, boundary validation) | FR-013 – FR-024 | 🟡 Map lookup missing |
| DOM-02 Agri Indicator Engine (NDVI seasons, irrigation, drought & weather, market access) | FR-025 – FR-036 | 🟡 Synthetic data only |
| DOM-03 Risk Scoring Model (gradient boosting, score bands, not-scorable handling) | FR-037 – FR-054 | 🟡 AUC below target |
| DOM-04 Explainability & Fairness (SHAP reason codes, fairness report) | FR-055 – FR-065 | 🟡 Fairness report offline only |
| DOM-05 Officer Decision Desk (risk card, decision and override capture) | FR-066 – FR-076 | ✅ (maker-checker ❌) |
| DOM-06 Portfolio Risk (portfolio map and aggregates) | FR-077 – FR-082 | 🟡 Aggregates only, map ❌ |

---

## 3. Functional requirements traceability

### 3.1 AUTH — Authentication & Role-Based Access Control

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-001 | OIDC login via Keycloak, Authorization Code + PKCE (S256) | AUTH | `auth/authClient.ts`, `auth/AuthProvider.tsx`; realm client `kshetrapal-web` | — | `KeycloakIT.keycloakTokensAreAcceptedAndIdentityIsTheSubject`; `auth/auth.test.tsx › "shows a signing-in screen until Keycloak init resolves"` | ✅ |
| FR-002 | Tokens in memory only | AUTH | `auth/authClient.ts` | — | `auth/auth.test.tsx › "never writes tokens to web storage"` | ✅ |
| FR-003 | RS256 token validation (`iss`, `aud`, `exp`, `nbf`, `sub`) | AUTH | `security/SecurityConfig.jwtDecoder`, `tokenValidator` | — | `TokenValidationTest.expiredTokenIsRejected`, `wrongIssuerIsRejected`, `hmacAlgorithmConfusionIsRejected` (+17) | ✅ |
| FR-004 | Map only the four Kshetrapal realm roles; principal = `sub` | AUTH | `security/KeycloakRoleConverter`, `security/Roles` | — | `KeycloakRoleConverterTest.mapsOnlyKshetrapalRealmRoles`, `principalNameIsTheSubjectNotTheUsername` | ✅ |
| FR-005 | `GET /api/v1/me`; UI roles only from `/me` | AUTH | `controller/CurrentUserController` | — | `auth/auth.test.tsx › "takes roles only from GET /api/v1/me"`; `AuthorizationMatrixTest.aValidTokenWithoutRolesReachesNothingButMe` | ✅ |
| FR-006 | Server-side role matrix; 403 before body validation | AUTH | `security/SecurityConfig` URL rules + `@PreAuthorize(Roles.*)` | — | `AuthorizationMatrixTest.matrixIsEnforced`, `forbiddenRoleGets403EvenForAnInvalidBody` | ✅ |
| FR-007 | Ignore identity headers; bearer header only | AUTH | `security/JwtActorProvider` | — | `TokenValidationTest.identityHeadersAreIgnored`, `otherSchemesAndTokenLocationsAreNotAccepted` | ✅ |
| FR-008 | Role-based navigation and route guard | AUTH | `lib/access.ts`, `auth/RequireScreen.tsx`, `routes.tsx` | — | `lib/lib.test.ts › "shows each role only its own navigation"`, `"mirrors the backend matrix"`; `pages/__tests__/access.test.tsx › "a token without a Kshetrapal role sees no navigation"` | ✅ |
| FR-009 | Refresh once on 401; session-expired screen | AUTH | `api/client.ts`, `auth/AuthGate.tsx` | — | `api/client.test.ts › "refreshes once after a 401 and retries with the new token"`; `auth/auth.test.tsx › "treats a 401 that survives a refresh as an expired session"` | ✅ |
| FR-010 | Sign out through Keycloak | AUTH | `auth/AuthProvider.tsx`, `components/layout/AppShell.tsx` | — | `auth/auth.test.tsx › "signs out through Keycloak"` | ✅ |
| FR-011 | Per-user rate limit (300 req, 30 writes per min) → 429 | AUTH | `security/UserRateLimitFilter`, `RateLimitProperties` | — | `UserRateLimitFilterTest.writesAreLimitedPerUserAndWindow`; `RateLimitIT.writesOverTheLimitGet429AndAreNotProcessed` | ✅ |
| FR-012 | Public, non-revealing health; unknown paths denied | AUTH | `SecurityConfig` (`/actuator/health*`, `denyAll`) | — | `SecurityAuditIT.healthIsPublicAndRevealsNothing`; `TokenValidationTest.healthAndUnknownPathsWithoutTokenAreNotExposed` | ✅ |

### 3.2 DOM-01 — Parcel Registry

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-013 | Register parcel (ID, WKT, optional attributes) | DOM-01 | `POST /api/v1/parcels` → `controller/ParcelController.register`, `service/ParcelService.register` | `parcels` | `ParcelApiIT.registerStoresValidatedGeometryWithGeodesicAreaAndAudit`; `ParcelControllerTest.registerReturns201` | ✅ |
| FR-014 | Unique, well-formed parcel ID; duplicate → 409 | DOM-01 | `ParcelService.register` (`PARCEL_ALREADY_EXISTS`); `dto/Patterns.PARCEL_ID` | `parcels` (`uq_parcels_parcel_id`, `ck_parcels_parcel_id_format`) | `ParcelApiIT.duplicateParcelIdIsConflict`; `SchemaConstraintsIT.invalidGeometryAndDuplicateParcelIdsAreRejected` | ✅ |
| FR-015 | Structural geometry validation (JTS) | DOM-01 | `service/GeometryValidator.validate` | — | `GeometryValidatorTest.invalidGeometryIsRejected`, `tooManyVerticesIsRejected`, `blankAndOverlongWktAreRejected` | ✅ |
| FR-016 | PostGIS validity, geodesic area, 0.01–100 ha | DOM-01 | `repository/GeometryMeasurementRepository.measure`, `GeometryValidator.checkArea` | `parcels` (`ck_parcels_boundary_valid`, `ck_parcels_geodesic_area`) | `ParcelApiIT.invalidAndImplausibleGeometryIsNotStored`; `GeometryValidatorTest.areaOutsidePlausibleRangeIsRejected` | ✅ |
| FR-017 | Store MultiPolygon 4326 + centroid | DOM-01 | `entity/Parcel`, `GeometryValidator` | `parcels.boundary`, `parcels.centroid` | `GeometryValidatorTest.polygonIsNormalisedToMultiPolygonInEpsg4326`, `multiPolygonIsAccepted` | ✅ |
| FR-018 | Get parcel by ID (≤ 2 s) | DOM-01 | `GET /api/v1/parcels/{parcelId}` → `ParcelService.get` | `parcels` | `ParcelControllerTest.getValidatesPathAndReturns404`; `ParcelApiIT.unknownParcelIs404`; LIVE p95 36.6 ms | ✅ |
| FR-019 | Client-side WKT pre-validation without repair | DOM-01 | `lib/wkt.ts` | — | `lib/lib.test.ts › "rejects an unclosed ring without repairing it"`, `"warns about swapped latitude/longitude but does not change anything"` | ✅ |
| FR-020 | Registration, lookup and detail screens | DOM-01 | `pages/ParcelRegisterPage.tsx`, `ParcelManagementPage.tsx`, `ParcelDetailPage.tsx`, `components/parcel/ParcelLookup.tsx` | — | `pages/__tests__/screens.test.tsx › "validates locally, sends the boundary unchanged and shows the stored parcel"`, `"shows geometry errors returned by the API"` | ✅ |
| FR-021 | Audit `PARCEL_REGISTERED` | DOM-01 | `ParcelService.register` → `audit/AuditService.record` | `audit_events` | `ParcelApiIT.registerStoresValidatedGeometryWithGeodesicAreaAndAudit` | ✅ |
| FR-022 | Locate parcel on a map / boundary map | DOM-01 | — | — | — | ❌ |
| FR-023 | Parcel list and attribute search | DOM-01 | — (no `GET /api/v1/parcels` list) | — | — | ❌ |
| FR-024 | Correct or retire a parcel record | DOM-01 | — (immutable by design) | — | — | ❌ |

### 3.3 DOM-02 — Agricultural Indicator Engine

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-025 | NDVI and vigour history over 5 seasons | DOM-02 | `app/indicators/vegetation.py`, `seasons.py`, `engine.py` | `assessments.engine_response` | `test_indicator_calculations.py::test_history_aggregation_formulas`, `::test_all_fallow_has_no_vigour`, `::test_ols_slope_edge_cases` | ✅ |
| FR-026 | NDVI from GeoTIFF catalog (coverage ≥ 0.6, ≥ 3 acquisitions) | DOM-02 | `app/indicators/providers/raster.py` (rasterio) | — | `test_indicator_calculations.py::test_raster_catalog_end_to_end`, `::test_nodata_and_coverage`; `test_indicator_engine.py::test_raster_ndvi_used_and_labelled` | 🟡 Test rasters only |
| FR-027 | Rainfall, drought and temperature indicators | DOM-02 | `app/indicators/weather.py` | `assessments.engine_response` | `test_indicator_calculations.py::test_rainfall_deviation`, `::test_drought_index_and_levels`, `::test_heat_stress_days` | ✅ |
| FR-028 | Irrigation indicators with consistency checks | DOM-02 | `app/indicators/irrigation.py` | `assessments.engine_response` | `test_indicator_calculations.py::test_valid_record`, `::test_invalid_records`; `test_indicator_engine.py::test_inconsistent_irrigation_rejected` | ✅ |
| FR-029 | Geodesic market and road distances; no straight-line road distance | DOM-02 | `app/indicators/market.py`, `providers/vector.py` | `assessments.engine_response` | `test_indicator_calculations.py::test_geodesic_distance`, `::test_indices`; `test_assessment.py::test_vector_layer_straight_line_never_used_as_road_distance` | ✅ |
| FR-030 | Engine geometry: CRS, geodesic area, mismatch warning | DOM-02 | `app/indicators/geometry.py` (Shapely, pyproj) | — | `test_indicator_geometry.py::test_area_not_from_degrees`, `::test_declared_area_mismatch_warns`, `::test_swapped_lat_lon_hint` | ✅ |
| FR-031 | Provenance per group; no fallback to synthetic | DOM-02 | `app/indicators/provenance.py`, `engine._choose` | `assessments.uses_synthetic_data` | `test_assessment.py::test_every_group_has_provenance`, `::test_synthetic_ndvi_never_called_satellite`; `test_indicator_engine.py::test_missing_raster_coverage_never_falls_back_to_synthetic` | ✅ |
| FR-032 | No imputation; flag source-imputed values | DOM-02 | `app/indicators/model_input.py`, `weather.py` | — | `test_indicator_calculations.py::test_missing_rainfall_not_imputed`; `test_assessment.py::test_imputed_values_flagged` | ✅ |
| FR-033 | Exactly the 59-feature model input | DOM-02 | `app/indicators/model_input.py`, `app/scoring/feature_contract.py` | — | `test_indicator_engine.py::test_feature_names_types_and_no_identifiers`; `test_assessment.py::test_feature_order_and_count`, `::test_no_identifier_or_outcome_inputs` | ✅ |
| FR-034 | Internal indicator endpoints | DOM-02 | *(engine)* `POST /api/v1/indicators/calculate`, `GET /api/v1/indicators/{parcel_id}`, `POST /api/v1/indicators/geometry/validate`, `GET /api/v1/indicators/health` (`app/api/v1/indicators.py`) | — | `test_indicator_api.py::test_fully_supplied`, `::test_stored_then_provider`, `::test_validate_valid`, `::test_health` | ✅ |
| FR-035 | Indicators for ≥ 95% of pilot parcels | DOM-02 | `app/indicators/engine.calculate`, `providers/synthetic.py` | — | `test_indicator_engine.py::test_synthetic_parcels_reproduce_training_features` (300-parcel sample) | 🟡 Sample |
| FR-036 | UI indicator panels; missing = "Not available" | DOM-02 | `components/assessment/Indicators.tsx`, `lib/engine.ts` | — | `lib/lib.test.ts › "keeps missing indicator values as null"`; `pages/__tests__/assessment.test.tsx › "renders all eight sections and splits factors by SHAP direction"` | ✅ |

### 3.4 DOM-03 — Risk Scoring Model & Assessment

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-037 | Reproducible gradient-boosting training; XGBoost vs LightGBM | DOM-03 | `app/training/pipeline.py`, `__main__.py` | — | `test_training_pipeline.py::test_both_models_trained_and_compared`, `::test_selection_uses_validation_only`, `::test_reproducible` | ✅ |
| FR-038 | Seeded, disjoint district split | DOM-03 | `app/training/split.py` | — | `test_training_pipeline.py::test_disjoint_and_complete`, `::test_trained_split_has_no_district_overlap` | ✅ |
| FR-039 | Leakage checks | DOM-03 | `app/training/pipeline.py`, `app/scoring/feature_contract.py` | — | `test_training_pipeline.py::test_all_pipeline_leakage_checks_passed`, `::test_district_constant_proxy_is_detected` | ✅ |
| FR-040 | Probability, score = round(100p), configurable bands | DOM-03 | `app/scoring/risk_bands.py`, `app/scoring/service.py` | `assessments.risk_probability`, `risk_score`, `risk_band` | `test_explainability.py::test_band_assignment`, `::test_risk_score`, `::test_configured_bands_used_by_service` | ✅ |
| FR-041 | Withhold score (`PARTIALLY_AVAILABLE` + reason) | DOM-03 | `app/assessment/service.py`, `compatibility.py`, `errors.py` | `assessments` (`ck_assessments_score_only_when_completed`) | `test_assessment.py::test_insufficient_indicators_for_new_parcel`, `::test_feature_schema_mismatch_withholds_score`; `AssessmentApiIT.partialAssessmentIsStoredWithoutAnyScore`; `SchemaConstraintsIT.scoreCanOnlyExistForCompletedAssessments` | ✅ |
| FR-042 | Prediction-point and season enforcement | DOM-03 | `app/assessment/compatibility.py`, `app/indicators/seasons.py` | — | `test_assessment.py::test_prediction_point`; `test_indicator_engine.py::test_outcome_season_rejected` | ✅ |
| FR-043 | Versioned, integrity-checked model artefacts | DOM-03 | `app/scoring/artifacts.py`; `models/LATEST`, `models/3.0.0-xgboost-f101f302/` | — | `test_training_pipeline.py::test_artifact_files_and_metadata`, `::test_corrupt_model_file_is_incompatible`, `::test_path_traversal_version_rejected`, `::test_tampered_dataset_rejected` | ✅ |
| FR-044 | Model loaded once per process | DOM-03 | `main.py` lifespan, `app/scoring/service.py` | — | `test_assessment.py::test_model_loaded_once_not_per_request` | ✅ |
| FR-045 | Create assessment (new terms or re-assessment), store full engine JSON | DOM-03 | `POST /api/v1/assessments` → `controller/AssessmentController.create`, `service/AssessmentService.create`; *(engine)* `POST /api/v1/assessment/farm` | `loan_applications`, `assessments`, `audit_events` | `AssessmentApiIT.completedAssessmentIsStoredWithFullEngineResponse`, `reassessmentUsesStoredTermsAndDecisionsAreRecordedOnce` | ✅ |
| FR-046 | Idempotency-Key replay and conflict | DOM-03 | `AssessmentService.replay` | `assessments.idempotency_key`, `request_fingerprint` | `AssessmentApiIT.idempotencyKeyPreventsDuplicates`; `AssessmentControllerTest.idempotentReplayReturns200`; LIVE 8 concurrent → 1 row | ✅ |
| FR-047 | Engine outage → no record, controlled error, audit | DOM-03 | `client/AssessmentEngineClient`, `AssessmentService.toApiException`, `recordEngineFailure` | `audit_events` | `AssessmentApiIT.engineOutagesCreateNoAssessment`; `AssessmentEngineClientTest.slowEngineTimesOut`, `unreachableEngineIsUnavailable` | ✅ |
| FR-048 | Validate engine response before storage | DOM-03 | `client/EngineResponseParser` | — | `EngineResponseParserTest.completedWithInconsistentScoreIsRejected`, `partialAssessmentCarryingAScoreIsRejected`, `statusAndHttpCodeMustAgree` | ✅ |
| FR-049 | Loan-term validation (UI = API) | DOM-03 | `dto/LoanTermsRequest`, `lib/loanTerms.ts` | `loan_applications` (CHECKs) | `AssessmentControllerTest.invalidLoanTermsAreRejected`; `lib/lib.test.ts › "validates loan terms like the API"` | ✅ |
| FR-050 | Five-step assessment wizard with idempotent retry | DOM-03 | `pages/AssessmentNewPage.tsx` | — | `pages/__tests__/assessment.test.tsx › "runs the five steps and shows the scored result with the exact request contract"`, `"reports engine outages and lets the officer retry with the same idempotency key"` | ✅ |
| FR-051 | Assessment list with filters and pagination | DOM-03 | `GET /api/v1/assessments` → `AssessmentService.list`, `service/AssessmentFilter` | `assessments`, `officer_decisions` | `AssessmentApiIT.listSupportsPaginationAndFilters`, `listFiltersByDecisionStatusAndSeveralStatuses`; `AssessmentControllerTest.listValidatesFilters` | ✅ |
| FR-052 | Eight-section assessment detail; no score unless COMPLETED | DOM-03 | `GET /api/v1/assessments/{id}`; `pages/AssessmentDetailPage.tsx`, `components/assessment/*` | `assessments`, `officer_decisions` | `pages/__tests__/assessment.test.tsx › "renders all eight sections and splits factors by SHAP direction"`, `"never shows a score for partial results, even if risk were present"` | ✅ |
| FR-053 | ROC-AUC ≥ 0.75 on synthetic holdout | DOM-03 | `app/training/evaluation.py`; `models/.../metrics.json` | — | `test_training_pipeline.py::test_generator_reference_reported`; 10-split mean test AUC 0.800 (fixed-seed 0.751) | ✅ Met |
| FR-054 | Batch assessment | DOM-03 | *(engine)* `POST /api/v1/assessment/farm/batch` only | — | `test_assessment.py::test_over_several_parcels`, `::test_mixed_results`, `::test_limits` | 🟡 Engine only |

### 3.5 DOM-04 — Explainability & Fairness

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-055 | Exact TreeSHAP + additivity; withhold on failure | DOM-04 | `app/explainability/shap_explainer.py` | `assessments.engine_response` | `test_explainability.py::test_additivity_and_native_agreement`, `::test_additivity_failure_raises`; `test_assessment.py::test_shap_failure_withholds_score` | ✅ |
| FR-056 | Top contributors split by SHAP sign (N = 5, \|SHAP\| ≥ 0.01) | DOM-04 | `app/explainability/reason_codes.py`, `lib/engine.ts`, `components/assessment/Explanation.tsx` | — | `test_explainability.py::test_top_n_respected`, `::test_small_contribution_ignored`; `lib/lib.test.ts › "splits contributors strictly by SHAP sign"` | ✅ |
| FR-057 | Controlled reason codes with value support | DOM-04 | `app/explainability/reason_codes.py` | — | `test_explainability.py::test_risk_reason_requires_risky_value`, `::test_protective_reason`, `::test_categorical_direction_enforced`, `::test_mapping_covers_all_features` | ✅ |
| FR-058 | Reasons for 100% of scores | DOM-04 | Engine `app/scoring/service.py`; Core `client/EngineResponseParser` | — | `test_explainability.py::test_every_prediction_has_supported_reasons`; `EngineResponseParserTest.completedWithoutExplanationOrModelVersionIsRejected` | ✅ |
| FR-059 | Global SHAP importance report | DOM-04 | `app/training/reports.py`; `models/.../evaluation/evaluation_report.md` | — | `test_training_pipeline.py::test_artifact_files_and_metadata` | ✅ |
| FR-060 | Offline fairness evaluation across landholding bands | DOM-04 | `app/training/fairness.py`; `models/.../evaluation/fairness_report.md/.json` | — | `test_training_pipeline.py::test_report_structure`, `::test_small_groups_flagged_insufficient` | 🟡 Offline, in-house, one grouping |
| FR-061 | Fairness report in API/UI | DOM-04 | — (`fairness_summary` in `metadata.json` only) | — | — | ❌ |
| FR-062 | Model information for authorised roles | DOM-04 | `GET /api/v1/model-info` → `controller/ModelInfoController`; *(engine)* `GET /api/v1/model/info`; `pages/ModelInfoPage.tsx` | — | `SecurityAuditIT.modelInfoIsPassedThroughForAnalystsOnly`; `pages/__tests__/screens.test.tsx › "shows model metrics and the synthetic-data warning"`, `"reports model-info outages"` | ✅ |
| FR-063 | Analyse and compare assessments | DOM-04 | `pages/AnalysisPage.tsx` | — | `pages/__tests__/screens.test.tsx › "analyses and compares two completed assessments"` | ✅ |
| FR-064 | What-if analysis | DOM-04 | — | — | — | ❌ |
| FR-065 | Decision-support and synthetic-data disclaimers | DOM-04 | Engine `disclaimers`; `dto/AssessmentResponse.NOTICE`; `components/assessment/Warnings.tsx` | — | `test_assessment.py::test_disclaimers`; `EngineResponseParserTest.missingDisclaimersAreRejected`; `AssessmentControllerTest.createReturns201WithLocationAndDecisionSupportNotice` | ✅ |

### 3.6 DOM-05 — Officer Decision Desk

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-066 | Record one of four decisions with comments | DOM-05 | `POST /api/v1/assessments/{id}/decision` → `AssessmentController.decide`, `service/DecisionService.record`; `pages/DecisionPage.tsx` | `officer_decisions` | `AssessmentControllerTest.decisionIsValidatedAndRecorded`; `pages/__tests__/decision.test.tsx › "validates, confirms and records without sending an officer ID"` | ✅ |
| FR-067 | Override rule + mandatory reason | DOM-05 | `DecisionService.isOverride`; `lib/override.ts` | `officer_decisions` (`ck_officer_decisions_override`) | `DecisionRulesTest.overrideRules`; `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly`; `decision.test.tsx › "requires an override reason for REJECT on a Low estimate"` | ✅ |
| FR-068 | Officer = token `sub`; mismatch → 403 audited | DOM-05 | `DecisionService.record`, `security/JwtActorProvider` | `officer_decisions.officer_id`, `officer_roles`; `audit_events` | `SecurityAuditIT.decisionIsAttributedToTheTokenSubjectAndSpoofingIsRefused`, `decisionWithoutOfficerIdUsesTheCallerAndAdminRoleIsRecorded` | ✅ |
| FR-069 | One decision per assessment and per application | DOM-05 | `DecisionService.record` (`DECISION_ALREADY_RECORDED`) | `officer_decisions` (`uq_officer_decisions_assessment`, `uq_officer_decisions_application`) | `AssessmentApiIT.reassessmentUsesStoredTermsAndDecisionsAreRecordedOnce`; `decision.test.tsx › "handles a duplicate decision (409) without losing the form"` | ✅ |
| FR-070 | No decision on FAILED assessments | DOM-05 | `DecisionService.record` (`ASSESSMENT_NOT_DECIDABLE`) | `assessments` | `AssessmentApiIT.failedAssessmentCannotCarryADecision`; `decision.test.tsx › "refuses decisions on failed assessments"` | ✅ |
| FR-071 | `DECISION_RECORDED` status; no approval state | DOM-05 | `entity/ApplicationStatus` | `loan_applications` (`ck_loan_applications_status`) | `DecisionRulesTest.applicationStatusNeverImpliesALoanDecision`; `SchemaConstraintsIT.loanApplicationsHaveNoApprovalStateAndValidTerms` | ✅ |
| FR-072 | Pending-decision queue with exact total | DOM-05 | `GET /api/v1/assessments?hasDecision=false&status=…`; `pages/PendingDecisionsPage.tsx` | `assessments`, `officer_decisions` | `decision.test.tsx › "asks the API for undecided, decidable assessments and shows the exact total"` | ✅ |
| FR-073 | Confirmation, read-only existing decision, in-place errors | DOM-05 | `pages/DecisionPage.tsx`, `components/assessment/DecisionSummary.tsx` | — | `decision.test.tsx › "shows an existing decision instead of the form"`, `"shows the server override rule and authorization failures"` | ✅ |
| FR-074 | Decision review with filters | DOM-05 | `GET /api/v1/decisions` → `controller/DecisionReviewController`, `service/DecisionReviewService`; `pages/DecisionReviewPage.tsx` | `officer_decisions` | `SecurityAuditIT.creditManagersReviewDecisionsByOfficer` | ✅ |
| FR-075 | Audit `OFFICER_DECISION_RECORDED` | DOM-05 | `DecisionService.record` → `AuditService.record` | `audit_events` | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId` | ✅ |
| FR-076 | Maker-checker approval; branch scoping | DOM-05 | — | — | — | ❌ |

### 3.7 DOM-06 — Portfolio Risk Dashboard

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-077 | Exact totals by status, band distribution, recent 8 | DOM-06 | `pages/DashboardPage.tsx` (`useTotal` with `size=1`) over `GET /api/v1/assessments` | `assessments` | `pages/__tests__/dashboard.test.tsx › "shows backend totals, band distribution and recent assessments"`, `"shows an empty state with no assessments"` | ✅ |
| FR-078 | Role-specific cards and quick actions | DOM-06 | `DashboardPage.tsx` over `GET /api/v1/decisions`, `GET /api/v1/audit-events` | `officer_decisions`, `audit_events` | `dashboard.test.tsx › "shows backend totals, band distribution and recent assessments"`; `decision.test.tsx › "asks the API for undecided, decidable assessments and shows the exact total"` | ✅ |
| FR-079 | Portfolio filtering and pagination | DOM-06 | `pages/AssessmentListPage.tsx`, `lib/useFilters.ts`; `GET /api/v1/assessments` | `assessments` | `AssessmentApiIT.listSupportsPaginationAndFilters`; `pages/__tests__/screens.test.tsx › "sends filters to the API and paginates"` | ✅ |
| FR-080 | Portfolio map by risk band | DOM-06 | — | — | — | ❌ |
| FR-081 | Geographic and exposure aggregates | DOM-06 | — | — | — | ❌ |
| FR-082 | Portfolio report export | DOM-06 | — | — | — | ❌ |

### 3.8 ADM — Audit, Administration & Platform Behaviour

| Req ID | Requirement | Module | API / implementation | DB entity | Test case | Status |
|---|---|---|---|---|---|---|
| FR-083 | Audit every write, engine failure and denial (actor, roles, outcome, request ID) | ADM | `audit/AuditService`, `security/AccessDeniedRecorder` | `audit_events` | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId`; `IdentityMigrationIT.verifiedRowsMustCarryRolesAndOutcome` | ✅ |
| FR-084 | Append-only audit; runtime role cannot tamper | ADM | Triggers `trg_audit_events_append_only`, `trg_audit_events_no_truncate`; `db/roles/least_privilege_runtime_role.sql` | `audit_events` | `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly`; `LeastPrivilegeRoleIT.runtimeRoleCannotTamperWithTheAuditTrail` | ✅ |
| FR-085 | Admin audit viewer with filters | ADM | `GET /api/v1/audit-events` → `controller/AuditEventController`, `service/AuditQueryService`; `pages/AuditPage.tsx` | `audit_events` | `SecurityAuditIT.onlyAdminsReadTheAuditTrailAndLegacyRowsAreShownAsStored`; `screens.test.tsx › "distinguishes legacy unauthenticated events and offers no edit or delete"` | ✅ |
| FR-086 | No secrets, tokens, WKT, coordinates or amounts in audit and logs | ADM | `service/LogSafe`, `AuditService` | `audit_events` | `SecurityAuditIT.auditTrailStoresNoTokensOrSecrets`; `AssessmentApiIT.logsContainNoLoanAmountsCoordinatesOrParcelIds`; `test_assessment.py::test_logs_contain_no_sensitive_values` | ✅ |
| FR-087 | Denied entries use route template; 401 writes nothing | ADM | `security/AccessDeniedRecorder` | `audit_events` | `AuthorizationMatrixTest.deniedTargetIsTheRouteTemplateNotTheRawPath`, `deniedPathIdsAreNotRecorded`; `SecurityAuditIT.unauthenticatedAndInvalidRequestsWriteNoAuditRows` | ✅ |
| FR-088 | In-app user and role administration | ADM | — (Keycloak admin console) | — | — | ❌ |
| FR-089 | RFC 9457 problem responses without internals | ADM | `exception/GlobalExceptionHandler`, `security/SecurityProblemWriter`; `api/errors.ts` | — | `AssessmentControllerTest.unexpectedErrorIs500WithoutStackTrace`, `malformedJsonAndWrongMediaTypeAreControlled`; `api/client.test.ts › "parses problem+json into ApiError with code, errors and requestId"` | ✅ |
| FR-090 | `X-Request-Id` correlation | ADM | `config/RequestLoggingFilter` | `audit_events.request_id` | `SecurityAuditIT.auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId` | ✅ |

---

## 4. Non-functional and data requirements traceability (selected)

| Req ID (SRS) | Requirement | Implementation | Test / evidence | Status |
|---|---|---|---|---|
| NFR-PERF-01 | Parcel lookup ≤ 2 s | `ParcelService.get`, index `uq_parcels_parcel_id` | `docs/09-integration/05_performance_report.md` (p95 36.6 ms) | ✅ (single host) |
| NFR-PERF-04 | Bounded engine timeouts | `config/AssessmentEngineProperties` (2 s / 30 s) | `AssessmentEngineClientTest.slowEngineTimesOut` | ✅ |
| NFR-PERF-05 | Paginated lists (max 100) | `service/Paging`, `config/ApiProperties` | `AssessmentControllerTest.listValidatesFilters` | ✅ |
| NFR-PERF-07 | Desk review ≤ 10 min | — | — | TBD |
| NFR-SEC-02 | Token validation | `SecurityConfig.tokenValidator` | `TokenValidationTest` (20) | ✅ |
| NFR-SEC-07 | Rate limiting | `UserRateLimitFilter` | `RateLimitIT` | ✅ |
| NFR-SEC-09 | Least-privilege DB role | `db/roles/least_privilege_runtime_role.sql` | `LeastPrivilegeRoleIT.runtimeRoleHasOnlyTheRightsTheApiNeeds` | 🟡 Not active on the live DB |
| NFR-SEC-11 | Security scans | — | — | ❌ |
| NFR-REL-02 | No duplicate assessments on retry | `AssessmentService.replay` | `AssessmentApiIT.idempotencyKeyPreventsDuplicates`; LIVE | ✅ |
| NFR-REL-04 | Persistence across restarts | PostgreSQL | `AssessmentApiIT.storedHistorySurvivesAnApplicationRestart` | ✅ |
| NFR-REL-05 | Engine response validated | `EngineResponseParser` | `EngineResponseParserTest` (14) | ✅ |
| NFR-MNT-01 | Versioned migrations | Flyway V1, V2 | `SchemaConstraintsIT.migrationsCreateSchemaWithPostgis`; `IdentityMigrationIT.phase6RowsSurviveTheIdentityMigrationUnchanged` | ✅ |
| DR-04 | Score only when COMPLETED | `ck_assessments_score_only_when_completed` | `SchemaConstraintsIT.scoreCanOnlyExistForCompletedAssessments` | ✅ |
| DR-05 | No approval state | `ck_loan_applications_status` | `SchemaConstraintsIT.loanApplicationsHaveNoApprovalStateAndValidTerms` | ✅ |
| DR-08 | Append-only audit | Triggers | `SchemaConstraintsIT.overrideNeedsReasonAndAuditIsAppendOnly` | ✅ |
| AIR-03 | District-held-out evaluation | `app/training/split.py` | `test_training_pipeline.py::test_trained_split_has_no_district_overlap` | ✅ |
| AIR-04 | Leakage controls | `pipeline.py` | `test_training_pipeline.py::test_all_pipeline_leakage_checks_passed` | ✅ |
| AIR-09 | AUC ≥ 0.75 | — | `metrics.json` 10-split mean 0.800; fixed-seed test 0.751 | ✅ Met |
| XFR-02 | SHAP additivity | `shap_explainer.py` | `test_explainability.py::test_additivity_and_native_agreement`; LIVE 0.000016 | ✅ |
| XFR-08 | Fairness in app | — | — | ❌ |

---

## 5. Coverage summary

### 5.1 By module

| Module | FRs | ✅ | 🟡 | ❌ | FRs with a named automated test |
|---|---|---|---|---|---|
| AUTH | 12 | 12 | 0 | 0 | 12 |
| DOM-01 | 12 | 9 | 0 | 3 | 9 |
| DOM-02 | 12 | 10 | 2 | 0 | 12 |
| DOM-03 | 18 | 16 | 2 | 0 | 18 |
| DOM-04 | 11 | 8 | 1 | 2 | 9 |
| DOM-05 | 11 | 10 | 0 | 1 | 10 |
| DOM-06 | 6 | 3 | 0 | 3 | 3 |
| ADM | 8 | 7 | 0 | 1 | 7 |
| **Total** | **90** | **75** | **5** | **10** | **80** |

### 5.2 Verification statement

* **90** functional requirements are documented and traced.
* **90 / 90** were checked against the repository (code, schema and tests).
* **80** have implementation evidence and at least one named automated test: 75 fully implemented and 5 partial.
* **10** were confirmed absent: FR-022, FR-023, FR-024, FR-061, FR-064, FR-076, FR-080, FR-081, FR-082, FR-088.
* Test suites at the Phase 9 regression: Java 207/207, Python 298/298, frontend 91/91, live 116/116.
  Re-running them was outside the scope of this documentation task.

### 5.3 Tests not mapped to a specific FR

These existing tests support non-functional or setup concerns and are intentionally not listed against one FR:
`test_health.py` (13 service health checks), `test_synthetic_dataset.py` (31 synthetic-data quality checks,
SRS §14.3), `LeastPrivilegeRoleIT.applicationConnectsAsTheRuntimeRoleAndFlywayAsTheOwner`,
`LeastPrivilegeRoleIT.scriptIsIdempotentAndKeepsLogin`,
`KeycloakIT.realmRefusesBadCredentialsAndConfidentialClientPasswordGrant`, `TokenValidationTest.corsAllowsOnlyConfiguredOrigins`
and `dashboard.test.tsx › "opens the sidebar drawer on tablet widths"`.
