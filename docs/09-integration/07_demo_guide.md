# 07 · Jury demonstration guide

**Duration:** about 12 minutes.

**Data:** synthetic records only. Real client data and paid services are never used; everything runs on one
laptop with no internet dependency once the Docker images and npm and pip packages are installed.

**Credentials:** none appear in this guide. The four development users' passwords live only in
`services/core-api/.env` (`KSHETRAPAL_DEV_*_PASSWORD`); the presenter types them. Do not show `.env`, terminals that
print environment variables, or the Keycloak admin console on screen.

## 1 · Required services (start in this order)

PowerShell, from the repository root.

1. PostgreSQL + PostGIS and Keycloak (Docker Desktop must be running):

   ```powershell
   docker compose -f services/core-api/docker-compose.yml up -d
   ```

2. Python engine (loopback only). Run from the repository root; if the terminal is already in
   `services\ai-geo-engine`, skip the `cd`. If uvicorn reports `[Errno 10048]`, an engine is already running on
   :8000 (for example one restarted by `live_verify.py --outage`): use it, or stop it first.

   ```powershell
   cd services/ai-geo-engine; .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
   ```

3. Core API (new terminal; loads `.env` without printing it):

   ```powershell
   & services/core-api/run-local.ps1
   ```

4. Web app (new terminal):

   ```powershell
   npm --prefix frontend run dev
   ```

Then open **http://localhost:5173**. The origin must be `localhost`, not `127.0.0.1`: Keycloak redirects and CORS
are registered for it.

**Readiness check:**

```powershell
Invoke-RestMethod http://127.0.0.1:8080/actuator/health; Invoke-RestMethod http://127.0.0.1:8000/api/v1/assessment/health | Select-Object status
```

Expected: `UP` and `ready`.

**Optional rehearsal:** run the automated checks 10 minutes before the demo. The script prompts for passwords and
uses hidden input. Do not use `--outage` during the demo itself.

```powershell
.\services\ai-geo-engine\.venv\Scripts\python.exe tools\phase9\live_verify.py
```

## 2 · Test accounts (realm `kshetrapal`)

| Username | Role | Shows in the demo |
|---|---|---|
| `dev-officer` | Loan Officer | Steps 1–8 |
| `dev-manager` | Credit Manager | Step 9 |
| `dev-analyst` | Risk Analyst | Step 10 |
| `dev-admin` | Admin | Step 11 |

Use a private browser window per role, or sign out between roles.

## 3 · Demo parcels (synthetic, not yet registered on 2026-12-17)

Copy these values into the "Register parcel" form. They come from
`services/ai-geo-engine/data/synthetic/pilot/raw/parcels.csv` (`data_origin = SYNTHETIC`).

| Parcel ID | State / District / Village | Soil | Recorded area (ha) | Boundary WKT |
|---|---|---|---|---|
| `SYN-PB-LDH-000002` | Punjab / Ludhiana / Harihalli | ALLUVIAL | 0.878 | `POLYGON((75.7132095 30.9714986, 75.7143434 30.9724871, 75.7139185 30.9728454, 75.7127846 30.9718569, 75.7132095 30.9714986))` |
| `SYN-PB-LDH-000004` | Punjab / Ludhiana / Gopalpur | ALLUVIAL | 3.417 | `POLYGON((76.0340273 30.9713755, 76.0307149 30.9714664, 76.0306787 30.9704965, 76.0339911 30.9704056, 76.0340273 30.9713755))` |
| `SYN-PB-LDH-000005` | Punjab / Ludhiana / Basantgaon | ALLUVIAL | 4.735 | `POLYGON((75.6885821 30.7665856, 75.6885847 30.7698296, 75.6872139 30.7698304, 75.6872113 30.7665864, 75.6885821 30.7665856))` |

If a parcel is already registered, the form answers 409. Pick the next unregistered ID from the CSV, or simply
assess the already-registered parcel.

**Loan terms for the assessment:** amount `55000` INR, loan-to-scale-of-finance ratio `1.1`, crop `WHEAT`, season
`RABI_2023_24` (the default).

## 4 · Sequence and expected results

| # | Action | Expected result | Point to make |
|---|---|---|---|
| 1 | Open http://localhost:5173, sign in as `dev-officer` | Keycloak login page; redirected back, signed in | PKCE login; tokens kept in memory only |
| 2 | Dashboard | Welcome; quick actions; assessment totals; risk-band bar; **Decision queue** count | Counts are exact API totals; "Synthetic demonstration data" notice in the header |
| 3 | Parcels → Register parcel, enter `SYN-PB-LDH-000002` | 201: computed geodesic area close to 0.878 ha, centroid | PostGIS validates the geometry. A self-intersecting boundary would be refused. |
| 4 | New assessment → parcel `SYN-PB-LDH-000002` → loan terms → Run | Result in under 1 s: status **Completed** | Browser → Core API → engine → PostgreSQL; the browser never calls the engine |
| 5 | Risk estimate card | Probability, score 0–100, band (Low / Medium / High), model version `3.0.0-xgboost-f101f302` | Bands are decision support, not lending policy |
| 6 | Explanation section | Top risk-increasing and protective factors, reason codes in plain language | SHAP TreeExplainer values; additivity is checked (base + ΣSHAP = logit p) |
| 7 | Indicators and Provenance tabs | Vegetation, NDVI, irrigation, rainfall/drought, temperature, market access, each labelled **synthetic** with its source and coverage | No synthetic value is presented as real satellite or weather data |
| 8 | Record decision → e.g. *Refer for review*, comments → confirm | "Decision recorded"; officer = `dev-officer` (from the token, not a form field) | Kshetrapal never decides. A decision against the band (e.g. Reject on Low) requires an override reason. |
| 9 | Sign out; sign in as `dev-manager` → Decision review | The decision just recorded, override flag, filters (officer, decision, override) | Manager review is read-only; the manager cannot create assessments or decide (the API answers 403) |
| 10 | Sign in as `dev-analyst` → Model information, Indicators & explanations | Model version, 59 features, evaluation metrics with **10-split mean test ROC-AUC 0.800** (fixed-seed 0.751), synthetic-data warning | Target 0.75 met on both the primary 10-split mean and the fixed-seed split; nothing tuned on test data |
| 11 | Sign in as `dev-admin` → Audit events | `PARCEL_REGISTERED`, `ASSESSMENT_CREATED`, `OFFICER_DECISION_RECORDED` with actor ID, roles, outcome and request ID; filter by outcome `DENIED` | Append-only audit; no tokens, coordinates or loan amounts stored |

**Optional security moment (30 s):** while signed in as `dev-analyst`, open http://localhost:5173/audit. Expected:
"not available for your role". If you call the API directly with an analyst token, the answer is 403; the admin
then sees the `ACCESS_DENIED` event with the analyst's identity.

## 5 · What not to claim

* The data is synthetic; there are no real farms, borrowers or satellite scenes.
* The model's test ROC-AUC meets the 0.75 target: headline 10-split mean 0.800 (σ 0.037); fixed-seed split 0.751.
* Kshetrapal does not approve or reject loans.
* The local stack is development mode (HTTP, dev Keycloak), not production-hardened (see 03 and 06).

## 6 · Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Login loops or "Invalid redirect" | The app was opened on `127.0.0.1:5173`; use `localhost:5173` |
| Assessment answers "engine unavailable" (503) | Start the engine (step 2); the API recovers without a restart |
| "Too many requests" (429) | More than 30 write actions per minute by one user; wait for the shown seconds |
| Keycloak: "Account is not fully set up" | The dev user lacks an email; see `docs/06-security/03_…` |
| Port 5432 already in use | Set `KSHETRAPAL_DB_PORT` (this machine uses 55432) |
