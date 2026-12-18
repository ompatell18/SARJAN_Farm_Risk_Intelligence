# 06 · Assessment workflow

## Five steps (`/assessments/new`, LOAN_OFFICER and ADMIN)

1. **Select parcel.** Enter a parcel ID (or pick one seen in the 50 most recent assessments). The parcel is fetched
   with `GET /parcels/{id}`; an unregistered parcel blocks continuing (the backend requires registration).
2. **Loan terms.** Loan amount (required), loan-to-scale-of-finance ratio and/or scale of finance per ha (at least
   one), optional crop, financed season (default `RABI_2023_24`, the only season the current model supports; others
   are returned by the engine as not assessable). Checked against the same limits as `LoanTermsRequest`.
3. **Review.** Parcel record and terms side by side; nothing is sent yet.
4. **Submit.** `POST /assessments`. Engine outages (503/504/502) show a plain message that no assessment was created,
   with *Retry* (same idempotency key) and *Back to review*.
5. **Result.** Risk estimate or the no-score explanation, SHAP factors, warnings and limitations, disclaimers, and
   links to full details and to record a decision.

## How results are shown

| Status | Risk estimate | Explanation |
|---|---|---|
| COMPLETED | score /100, band, probability, model version, band thresholds | risk-increasing vs protective factors, reason codes |
| PARTIALLY_AVAILABLE | **no score** — "No risk score available" with the engine's reason (e.g. 36 inputs missing; nothing is imputed) | none |
| FAILED | **no score** — failure reason (e.g. invalid geometry) | none |

Rules enforced in code and tests:

* A score is rendered only when `status === 'COMPLETED'` **and** `risk` is non-null; for any other status the
  no-score panel is shown even if a `risk` object were present.
* Every estimate carries: "This is a risk estimate to support your judgement. It is not a loan approval or
  rejection." No screen uses approve/reject wording for model output.
* Factor direction comes from the **sign of the SHAP contribution** (positive increases risk, negative reduces it);
  the engine's direction label is not trusted on its own.
* Missing indicator values display "Not available" (never 0); missing and imputed inputs and insufficient coverage
  are listed in the provenance section.

## Assessment details (8 sections)

Overview (status, IDs, officer decision, disclaimers) · Parcel & loan terms (as assessed) · Agricultural indicators ·
Risk estimate · Explanation & reason codes · Data sources & provenance (synthetic-source flags, imputation,
coverage) · Warnings & limitations (blocking issues, warnings, engine limitations) · Model information (model used
by this assessment; current model metrics for roles allowed `GET /model-info`).

## Officer decision (`/assessments/:id/decision`)

* Decision types exactly as the API: APPROVE, REJECT, REFER_FOR_REVIEW, REQUEST_MORE_INFORMATION.
* Comments required (≤ 4000). Override reason (≤ 2000) required when the decision is an override, using the same
  rule as the backend: APPROVE on High, REJECT on Low, or APPROVE/REJECT on an assessment without a score.
* Shows "Recording as <username> (roles)" from `/me`; the backend records the token subject.
* A confirmation step summarises the decision before it is sent; after success the stored `DecisionResponse`
  (officer, roles, verified flag, time) is shown.
* 409 `DECISION_ALREADY_RECORDED`, 403, and 422 `OVERRIDE_REASON_REQUIRED` are handled in place without losing input.
* Existing decisions are displayed read-only; FAILED assessments cannot receive a decision.
