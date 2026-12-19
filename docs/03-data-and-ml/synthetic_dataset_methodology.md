# Kshetrapal – Synthetic Agricultural Dataset: Methodology & Target Generation

**Phase 2 deliverable** · Service: `services/ai-geo-engine` · Package: `app/datasets/synthetic/`

> **Every record in this dataset is synthetic.**
> * No real borrower, client, farmer or loan data is used anywhere.
> * NDVI values are **simulated satellite proxies** from a phenology model. They are **not** Sentinel-2 (or any other) observations.
> * The credit outcome (`target_high_risk`) is a **proxy label** generated from documented rules. It **cannot establish real-world creditworthiness** and must not be used to make lending decisions about real people.
> * District and state names and centroids are real places. They are used only to anchor plausible agro-climatic conditions. Parcels, villages, measurements and loans are all generated.

---

## 1. Reproducing the dataset

```powershell
cd services/ai-geo-engine
.venv\Scripts\python -m app.datasets.synthetic --n-parcels 5000 --seed 42 --name pilot
```

| Option | Default | Meaning |
|---|---|---|
| `--n-parcels` | 5000 | Number of parcels (50 – 2,000,000) |
| `--seed` | 42 | Master random seed. The same seed and options give byte-identical tables |
| `--target-prevalence` | 0.18 | Desired share of `target_high_risk = 1` (0.02 – 0.5) |
| `--history-start-year` | 2021 | Year of the first Kharif season in the history |
| `--name` | pilot | Output folder name |
| `--output-dir` | `SYNTHETIC_DATA_DIR` (`data/synthetic`) | Output root |
| `--formats` | `csv,parquet` | Storage formats |
| `--skip-reproducibility-check` | off | Skips regenerating the data to prove it is deterministic (faster at large sizes) |

The CLI exits with a non-zero code if any validation check fails. `manifest.json` records the configuration, the regeneration command, a content hash for each table and a SHA-256 for each file.

Programmatic use:

```python
from app.datasets.synthetic import SyntheticDatasetConfig, generate_dataset
ds = generate_dataset(SyntheticDatasetConfig(n_parcels=5000, seed=42))
X = ds.processed["model_features"][ds.feature_columns]
y = ds.processed["model_features"][ds.target_column]
```

Each component (parcels, irrigation, weather, crops, NDVI, market, loans, data gaps) draws from its own random stream, derived with `numpy.random.SeedSequence.spawn`. A change to one component therefore does not reshuffle the others.

## 2. Data architecture

```
data/synthetic/<name>/
├── raw/                         # generated "observations", one table per domain
│   ├── parcels                  # 1 row / parcel: location, area, soil, WKT boundary
│   ├── crop_history             # 5 rows / parcel: crop, sowing/harvest, duration, vigour
│   ├── seasonal_ndvi            # 5 rows / parcel: synthetic satellite NDVI statistics
│   ├── irrigation               # 1 row / parcel
│   ├── weather_seasonal         # 5 rows / parcel: rainfall, temperature, drought
│   ├── market_access            # 1 row / parcel
│   └── credit_outcomes          # 1 row / parcel: synthetic loan + proxy label
├── interim/                     # parcel-level indicators (imputed, aggregated)
│   ├── agri_indicators
│   └── weather_drought_indicators
├── processed/
│   ├── model_features           # model-ready: parcel_id + 64 features + target, no NaN
│   └── feature_columns.json
├── reports/
│   ├── data_dictionary.{csv,md}
│   └── quality_report.{json,md}
└── manifest.json
```

Every table is written as both Parquet (typed, compact, used by the ML pipeline) and CSV (human-readable). Join keys: `parcel_id` (all tables) and `record_id` = `<parcel_id>-S<season>` (seasonal tables). No database is needed in this phase. `parcels.boundary_wkt` is EPSG:4326 WKT and can be loaded later with `ST_GeomFromText(boundary_wkt, 4326)`.

### Module layout

| Module | Responsibility |
|---|---|
| `config.py` | `SyntheticDatasetConfig`: size, seed, prevalence, formats; validated on construction |
| `reference.py` | Agronomic reference tables: 21 districts in 13 states, 11 crops, irrigation, soils |
| `generator.py` | Simulation of parcels, irrigation, weather, crops, NDVI, market access and outcomes |
| `features.py` | Imputation and five-season aggregation into indicators; model-feature table |
| `validation.py` | 54 automated data-quality checks |
| `report.py` | Quality report (JSON and Markdown) |
| `dictionary.py` | Data dictionary covering every column of every table |
| `storage.py` | Layered CSV/Parquet writer and manifest |
| `__main__.py` | CLI |

## 3. Generation process

### 3.1 Seasons

There are six consecutive seasons: **five history seasons** (exported) and one **outcome season**. The outcome season is simulated internally and never exported.

| # | Season | Role |
|---|---|---|
| 1 | KHARIF_2021 | history |
| 2 | RABI_2021_22 | history |
| 3 | KHARIF_2022 | history |
| 4 | RABI_2022_23 | history |
| 5 | KHARIF_2023 | history |
| 6 | RABI_2023_24 | outcome: the season financed by the synthetic loan |

### 3.2 Parcels and geography

* Parcels are allocated to 21 agricultural districts with a multinomial draw on district weights. The districts are spread across Punjab, Haryana, Uttar Pradesh, Bihar, West Bengal, Madhya Pradesh, Maharashtra, Gujarat, Rajasthan, Karnataka, Andhra Pradesh, Telangana and Tamil Nadu.
* Synthetic villages (about 40 parcels each) are placed uniformly within a disc around the real district centroid. Parcels are jittered by up to about 3 km around their village.
* Farm area is log-normal around the district median landholding (0.6 ha in Purnia to 4 ha in Sri Ganganagar), clipped to 0.2–25 ha.
* The boundary is a rotated rectangle with aspect ratio 1–3 whose geodesic area matches `farm_area_ha` to within 0.04%.

### 3.3 Irrigation

* Availability is Bernoulli with the district irrigation share (18% in Yavatmal to 98% in Ludhiana), with a small adjustment for latent management quality.
* Source type comes from the district mix: canal, tubewell, open well, drip/sprinkler or tank.
* Reliability is Beta-distributed by source. Tubewell and drip have high means (about 0.8). Canal is about 0.63, open well 0.5 and tank 0.44.
* During a rainfall deficit, each source loses part of its buffer according to a source-specific erosion factor. Tank and open well lose the most; tubewell loses the least.

### 3.4 Weather and drought

* **Rainfall.** Each season's normal is the district annual normal multiplied by the Kharif share, or by the residual share for Rabi. Each district-season draws a regional shock *z* = 0.6·state + 0.8·district (so shocks are spatially correlated). The district rainfall factor is exp(cv·z − cv²/2), multiplied by a small parcel-level factor (cv 7%).
* **Temperature.** District baseline ± a regional anomaly (σ 0.7 °C), plus extra warming in dry seasons and parcel noise. The daily minimum is the maximum minus a diurnal range (9 °C Kharif, 13 °C Rabi). Heat-stress days count days above 35 °C (Kharif) or 32 °C (Rabi).
* **Drought index (regional).** max(0, −SPI-like *z*) + 0.3·max(0, heat anomaly). It is banded into NONE / MILD / MODERATE / SEVERE / EXTREME at 0.5, 1.0, 1.5 and 2.0.
* **Effective water deficit.** Kharif uses the parcel's own deficit. Rabi uses 0.4 × its own deficit + 0.6 × the preceding Kharif deficit, to represent soil-moisture and reservoir carry-over.

### 3.5 Crops

* The crop for each season is drawn from the district Kharif or Rabi crop mix. With probability 0.65 the farmer repeats the crop from the last season of the same type.
* Rainfed parcels in Rabi can only grow rainfed-capable crops (chickpea, mustard, sorghum). Otherwise they stay fallow, with probability 0.30, or 0.85 where no rainfed crop is suitable.
* Kharif fallow probability is 2%, plus 15% under a severe deficit (prevented sowing).
* Sowing happens in June–July (Kharif) or October–December (Rabi). A crop can only be sown 7–20 days after the previous harvest. If a late long-duration Kharif crop (for example cotton or pigeon pea) pushes Rabi sowing past 31 December, the Rabi season is fallow. Validation confirms that no two crop seasons overlap.
* Duration is uniform within each crop's agronomic range, for example rice 110–150 days and cotton 150–180 days.

### 3.6 NDVI (synthetic satellite proxy)

For each parcel-season, 10 acquisitions are simulated on a Gaussian phenology curve:

```
NDVI(t) = soil_base + (peak − soil_base) · exp(−((t − t_peak)/width)²) + ε,  ε ~ N(0, 0.025)
peak    = crop_reference_peak × vigour
vigour  = clip(1 + 0.07·soil_quality + 0.06·management − stress + N(0, 0.05), 0.30, 1.20)
stress  = crop_drought_sensitivity · deficit_eff · (1 − irrigation_buffer_eff) · 0.75 + 0.02 · max(0, heat anomaly)
```

* Fallow seasons have a near-flat soil curve with weed green-up (peak NDVI about 0.2).
* Acquisitions are cloud-masked with probability 0.05 + 0.35 × (the season's share of annual rain) × min(1, annual rain / 1200 mm). This makes monsoon seasons cloudier.
* Seasonal mean, minimum, maximum and standard deviation are computed from cloud-free acquisitions only.
* `crop_vigour_index` = observed peak NDVI ÷ the crop's reference peak.

### 3.7 Market access

* Distance to market is log-normal around the district median (7–16 km), clipped to 0.5–80 km.
* The chance of a paved road falls with distance. The gap to the nearest paved road is exponential by road type.
* `road_access_index` = road score × exp(−paved distance / 8).
* `market_access_index` = 0.6·exp(−distance / 30) + 0.4·road index.

### 3.8 Latent (unexported) factors

Two latent factors per parcel are **never exported**:

* `soil_quality`, which depends on soil type, plus noise.
* `management`, which is N(0, 1).

Both affect crop vigour, so observable NDVI partly reveals them. Both also affect the label directly. This reproduces the realistic situation where observable indicators explain the outcome only partly.

## 4. Synthetic target methodology

### 4.1 Definition

`target_high_risk = 1` when the synthetic seasonal crop loan reached **≥ 90 days past due** or was **restructured** within its 12-month observation window. Otherwise it is 0. Validation confirms that the label matches the generated `max_days_past_due` and `restructured_flag` on every row. About 30% of positives are restructurings, which represent calamity relief.

### 4.2 Loan at sanction (known before the outcome)

* `financed_crop` is the crop planned for the outcome season.
* `scale_of_finance_inr_ha` is an indicative per-crop value (₹28k–70k per ha).
* `loan_to_sof_ratio` is log-normal around 0.85, clipped to 0.3–1.8. It rises slightly with poor management.
* `loan_amount_inr` = area × scale of finance × ratio.

### 4.3 Probability model

```
logit(p) = b0 + r_obs + latent + outcome_shock
target   ~ Bernoulli(p)
```

`b0` is found by bisection so that the mean of *p* equals `target_prevalence`.

**Observable component `r_obs`.** It uses fixed coefficients and reference points, so the relationship does not depend on dataset size:

| Driver | Term | Coefficient | Direction |
|---|---|---|---|
| Crop vigour (5-season mean) | vigour_mean_5s − 0.90 | −2.4 | weaker canopy → higher risk |
| Vigour trend | vigour_trend_slope | −6.0 | declining vigour → higher risk |
| Vigour instability | vigour_std_5s − 0.08 | +3.0 | unstable production → higher risk |
| No irrigation | 1 − irrigation_available | +0.55 | rainfed → higher risk |
| Water availability | water_availability_index − 0.6 | −0.60 | more water → lower risk |
| Drought exposure | drought_exposure_seasons | +0.30 per season | |
| Rainfall variability | rainfall_dev_std_pct − 20 | +0.012 per pp | |
| Market remoteness | ln(distance_to_market_km / 10) | +0.40 | |
| Road access | road_access_index − 0.6 | −0.35 | |
| Leverage | loan_to_sof_ratio − 0.85 | +1.40 | |
| Over-leverage kink | max(0, ratio − 1.15) | +0.60 | non-linear |
| Monoculture | crop_diversity_count ≤ 1 | +0.25 | |
| Fallow history | fallow_seasons | +0.15 per season | |
| Drought × rainfed | (drought_exposure ≥ 2) × no irrigation | +0.35 | interaction |

**Unobserved components (never exported):**

* `latent = −0.45·management − 0.20·(soil_quality − mean)`.
* `outcome_shock = 0.55 · z_drought(outcome season, district) · (1 − 0.7·irrigation_buffer)`. This is the weather of the season *after* the history window, shared by all parcels in a district.

### 4.4 Why the target is not trivially learnable

On the pilot (5,000 parcels, seed 42):

| Diagnostic | Value |
|---|---|
| Prevalence | 17.6% |
| AUC of the generator's observable score (practical ceiling for any model on these features) | **0.767** |
| AUC of the true generating probability (includes the unobservable parts) | 0.791 |
| Best single-feature AUC (`vigour_mean_5s`) | 0.705 |
| Largest \|correlation\| of any feature with the target | 0.27 |

Several design choices keep the target realistic:

* Bernoulli sampling adds irreducible noise.
* Latent management and soil quality, and the outcome-season shock, are not observable.
* The shock is shared within a district, so outcomes cluster spatially.
* Signal is spread over 14 drivers with interactions and a non-linearity, so no single feature dominates.

**Phase 3 guidance:** a test AUC far above about 0.77 indicates leakage or a flawed split. Use grouped or spatial (district) splits.

### 4.5 Leakage controls

* All features come from the five history seasons and from loan terms known at sanction. Outcome-season weather, crops and NDVI are never exported.
* `max_days_past_due`, `restructured_flag` and `sanction_season_id` are kept out of `model_features`. Validation enforces this.
* Every feature must appear in the data dictionary as trainable.
* Validation fails if any feature has univariate AUC > 0.80 or |correlation| > 0.60 with the target. Both limits are widened by two standard errors to allow for sampling noise at small sizes.

### 4.6 Fairness controls

* The dataset has no personal, protected or demographic attributes: no name, caste, religion, gender, age, income or identity numbers. A column-name scan enforces this.
* State, district, village and coordinates are **excluded from model features**, to avoid geographic redlining. Agro-climatic risk enters only through agronomic indicators.
* `farm_area_ha` has **no direct effect** in label generation. It is exported as a feature but marked *"with fairness review"*, because landholding size correlates with socio-economic status. `loan_amount_inr` and `loan_amount_per_ha` scale with area. Phase 3 should run fairness diagnostics on landholding bands (marginal < 1 ha, small 1–2 ha, other).

## 5. Missing-value handling

| Where | Mechanism | Pilot rate | Treatment |
|---|---|---|---|
| `raw/seasonal_ndvi` NDVI statistics | Fewer than 3 of 10 acquisitions cloud-free | 0.06% of seasons | Raw value left null with `ndvi_quality_flag = INSUFFICIENT_CLEAR_OBS`. Interim layer imputes the median of the same district × season × crop, falling back to district × season, then season. Counted in `ndvi_imputed_seasons` |
| `raw/crop_history.crop_vigour_index` | Fallow (not applicable) or NDVI unobserved | 8.4% | Fallow seasons are excluded from vigour aggregates. Unobserved seasons are imputed as above |
| `raw/crop_history` sowing and harvest dates | Fallow season (structural) | 8.3% | Left null by design |
| `raw/weather_seasonal` rainfall | Rain-gauge gap, configurable (default 1%) | 1.0% | Raw value left null. Deviation imputed with the district × season median. Counted in `rainfall_imputed_seasons` |
| `interim/*` and `processed/*` | none | 0 | Validated: zero missing values, zero infinities |

## 6. Validation (54 checks)

The checks cover:

* unique parcel and loan IDs, and one row per parcel in every parcel-level table
* duplicate rows, coordinates and season records
* coordinates inside India's bounding box and the assigned district
* polygon validity and area accuracy
* NDVI range, min ≤ mean ≤ max ordering, and fallow NDVI below cropped NDVI
* rainfall consistency
* temperature validity and tmin < tmax
* drought index, class and level agreement
* irrigation field logic (NONE ⇔ not available ⇔ zero reliability)
* five-season completeness and season IDs
* documented-only missingness and missing-rate limits
* imputation counts
* agronomic ranges, crop durations, sowing months, and the rainfed-Rabi crop rule
* no overlap between crop seasons
* consistency between seasonal records and aggregates
* target is binary, prevalence is within max(0.02, 3.3·SE) of the configured value, and the label matches its definition
* leakage and fairness guards
* reproducibility: same seed gives identical tables; a different seed gives different data

Results are in `reports/quality_report.md`.

## 7. Limitations

1. **Proxy labels.** The outcome is generated by an assumed model. It encodes the designers' hypotheses about agricultural risk, not observed borrower behaviour. Model performance on this data says nothing about real-world default prediction.
2. **Simplified agronomy.** Crop choice, phenology, irrigation and drought are stylised. The model leaves out:
   * pests, prices, input costs and crop insurance
   * multiple cropping within a season
   * perennial and horticulture crops
   * intra-season rainfall timing
3. **Synthetic NDVI.** There are no atmospheric effects, mixed pixels, sensor noise structure or real cloud climatology. Real Sentinel-2 series will be noisier, and phenology varies more.
4. **Regional parameters are indicative.** District rainfall normals, irrigation shares, crop mixes and landholdings are rounded approximations, not official statistics.
5. **Geometry.** Parcels are rectangles that may overlap each other. They are adequate for PostGIS plumbing and buffer or raster sampling tests, not cadastral analysis.
6. **One loan per parcel and one outcome season.** There is no repeat borrowing, vintage effect or macroeconomic cycle beyond the regional drought shock.
7. **Small-size caveat.** Sizes below about 250 parcels are for smoke tests. Statistical checks widen their tolerances with sampling error.
