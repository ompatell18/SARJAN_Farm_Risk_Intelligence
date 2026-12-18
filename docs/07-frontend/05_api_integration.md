# 05 · API integration

All calls go through `ApiClient` (`src/api/client.ts`) to `VITE_API_BASE_URL` (the Java Core API). The Python
engine is never contacted from the browser.

## Client behaviour

| Concern | Implementation |
|---|---|
| Auth | `Authorization: Bearer <token>` from keycloak-js (`updateToken(30)` first) |
| Timeout | `AbortController`, `VITE_API_TIMEOUT_MS` (default 45 s; assessments can take tens of seconds) → `ApiError('TIMEOUT')` |
| Network failure | `ApiError(0, 'NETWORK_ERROR')` |
| Errors | problem+json `{status, code, detail, errors[], requestId}` → `ApiError`; plain-language text per code in `api/errors.ts`; request ID shown in error panels |
| 401 | one forced refresh + retry, then session expired |
| 403 | surfaced as "Not permitted"; no logout |
| Retries | queries retry once only for network/5xx; never for 4xx; mutations never retry automatically |
| Caching | TanStack Query: `staleTime` 30 s (me 5 min, model info 10 min); mutations invalidate affected lists |
| Fetch options | `credentials: 'omit'` (bearer only, no cookies), `cache: 'no-store'`, `redirect: 'error'` |
| Pagination | `page` (0-based) / `size`; lists render `PageResponse.totalElements/totalPages` |
| Filters | omitted when empty; datetime-local inputs converted to ISO-8601 instants |

## Endpoints used

| Method | Path | Used by | Notes |
|---|---|---|---|
| GET | `/api/v1/me` | shell, guards, decision page | only source of identity and roles |
| POST | `/api/v1/parcels` | register parcel | body = `RegisterParcelRequest`; 409 `PARCEL_ALREADY_EXISTS`, 422 `INVALID_GEOMETRY` |
| GET | `/api/v1/parcels/{parcelId}` | wizard step 1, parcel pages | 404 `PARCEL_NOT_FOUND` |
| POST | `/api/v1/assessments` | wizard | `{parcelId, loanTerms}` + `Idempotency-Key: web-<uuid>`; 201 new, 200 replay |
| GET | `/api/v1/assessments` | dashboard, history, analyst, pending | filters `parcelId,status,riskBand,modelVersion,applicationId,from,to,page,size` |
| GET | `/api/v1/assessments/{id}` | details, decision, analyst | `result` read defensively by `lib/engine.ts` |
| POST | `/api/v1/assessments/{id}/decision` | decision | `{decision, comments, overrideReason?}`; never `officerId` |
| GET | `/api/v1/decisions` | decision review, dashboard | filters `officerId,decision,override,from,to` |
| GET | `/api/v1/audit-events` | audit viewer, dashboard | filters `eventType,actorId,entityType,entityId,outcome,from,to` |
| GET | `/api/v1/model-info` | model page, details section 8 | only requested for RA/CM/ADMIN |

## Dashboard figures

Counts use `size=1` queries and read `totalElements`, i.e. **exact totals of all stored assessments** as reported
by the API (by status and by risk band), not a sample of the loaded page. They are labelled as API totals of
synthetic demonstration data, not portfolio exposure. The "awaiting decision" screen, by contrast, filters a single
page client-side (the API has no decision-status filter) and says so on screen.

## Idempotency

The wizard creates one `Idempotency-Key` per set of loan terms. Retrying after an engine outage reuses it, so the
backend returns the stored assessment (200) instead of creating a duplicate; the result screen says when that happened.
Changing any loan term generates a new key.
