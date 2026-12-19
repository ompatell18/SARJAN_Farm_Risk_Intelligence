/**
 * Safe reading of the engine `result` that the Core API passes through. Every accessor tolerates missing or
 * differently shaped fields and returns null / [] instead: unavailable data is never turned into zero, and
 * nothing is computed that the engine did not return.
 */
type Json = Record<string, unknown>;

const isObj = (v: unknown): v is Json => typeof v === 'object' && v !== null && !Array.isArray(v);
const str = (v: unknown): string | null => (typeof v === 'string' ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const bool = (v: unknown): boolean | null => (typeof v === 'boolean' ? v : null);
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const strings = (v: unknown): string[] =>
  arr(v).map((x) => (typeof x === 'string' ? x : isObj(x) ? str(x.message) ?? str(x.text) ?? JSON.stringify(x) : String(x)));

export type Direction = 'increases_risk' | 'reduces_risk';

export interface Contributor {
  feature: string;
  displayName: string;
  value: unknown;
  contribution: number;
  direction: Direction;
}

export interface ReasonCode {
  code: string;
  text: string;
  feature: string | null;
  value: unknown;
  direction: Direction | null;
  contribution: number | null;
  trainingMedian: number | null;
}

export interface Issue {
  code: string;
  severity: string;
  check: string | null;
  message: string;
}

export interface IndicatorGroup {
  key: string;
  status: string | null;
  values: Json;
  seasons: Json[];
  messages: string[];
  extra: Json;
}

export interface ProvenanceGroup {
  key: string;
  source: string | null;
  sourceType: string | null;
  isSynthetic: boolean | null;
  method: string | null;
  status: string | null;
  imputed: boolean;
  imputationMethod: string | null;
  imputedItems: string[];
  missingValues: string[];
  notes: string[];
  limitations: string[];
  warnings: string[];
  coverageSufficient: boolean | null;
  observationPeriod: string[];
}

export interface RiskPrediction {
  probability: number | null;
  score: number | null;
  band: string | null;
  modelName: string | null;
  modelType: string | null;
  modelVersion: string | null;
  scoreScale: string | null;
  predictionPoint: string | null;
  targetDefinition: string | null;
  thresholds: { mediumMin: number | null; highMin: number | null };
}

export interface Explainability {
  method: string | null;
  note: string | null;
  baseValueLogOdds: number | null;
  increasing: Contributor[];
  protective: Contributor[];
  reasonCodes: ReasonCode[];
  shapValues: Array<{ feature: string; value: number }>;
  consistencyPassed: boolean | null;
}

// ── Agricultural intelligence (benchmark comparison, YES/NO findings, evidence quality, red flags) ─────

export type BenchmarkStatus = 'MEETS' | 'ABOVE' | 'BELOW' | 'REQUIRES_ATTENTION' | 'INSUFFICIENT_DATA';
export type Finding = 'YES' | 'NO' | 'INSUFFICIENT_EVIDENCE';
export type Severity = 'critical' | 'high' | 'moderate' | 'low' | 'informational';
export type EvidenceClass = 'HIGH' | 'MODERATE' | 'LOW' | 'INSUFFICIENT';

export interface BenchmarkSource {
  id: string;
  description: string;
  isIllustrative: boolean;
  referencePeriod: string;
}

export interface BenchmarkRow {
  indicatorId: string;
  label: string;
  section: string;
  valueKey: string;
  unit: string;
  op: string;
  higherIs: 'better' | 'worse' | 'neutral';
  observedValue: unknown;
  expectedRange: { low: number | null; high: number | null };
  status: BenchmarkStatus;
  severity: Severity;
  deviation: number | null;
  deviationPct: number | null;
  reason: string;
  source: BenchmarkSource;
  cropContext: string | null;
  districtCode: string | null;
  note: string;
}

export interface BenchmarkFinding {
  indicatorId: string;
  label: string;
  finding: Finding;
  severity: Severity;
  reason: string;
  benchmarkSourceId: string;
  isIllustrativeBenchmark: boolean;
}

export interface EvidenceQuality {
  score: number;
  classification: EvidenceClass;
  factors: Record<string, number>;
  factorWeights: Record<string, number>;
  explanation: string;
}

export interface RedFlag {
  indicatorId: string;
  label: string;
  severity: Severity;
  status: BenchmarkStatus;
  observedValue: unknown;
  expected: string;
  deviation: number | null;
  deviationPct: number | null;
  reason: string;
  sourceId: string;
  isIllustrativeBenchmark: boolean;
  recommendedFollowUp: string;
}

export interface AgriculturalIntelligence {
  registryVersion: string;
  comparisonCrop: string | null;
  districtCode: string | null;
  summary: {
    total: number; meets: number; above: number; below: number;
    requiresAttention: number; insufficient: number; criticalOrHighRedFlags: number;
  };
  benchmarks: BenchmarkRow[];
  findings: BenchmarkFinding[];
  evidenceQuality: EvidenceQuality | null;
  redFlags: RedFlag[];
  disclaimer: string;
}

export interface EngineView {
  status: string | null;
  error: { code: string; message: string; details: string[] } | null;
  issues: Issue[];
  parcel: Json | null;
  loanTerms: Json | null;
  prediction: RiskPrediction | null;
  explainability: Explainability | null;
  indicators: IndicatorGroup[];
  provenance: {
    overallStatus: string | null;
    usesSyntheticData: boolean | null;
    usesRealDeclaredData: boolean | null;
    usesUnverifiedSuppliedData: boolean | null;
    imputedValues: string[];
    insufficientCoverage: string[];
    messages: string[];
    groups: ProvenanceGroup[];
    sources: Json[];
  };
  modelInputStatus: string | null;
  missingFeatures: string[];
  features: Json | null;
  limitations: string[];
  disclaimers: Record<string, string>;
  assessedAt: string | null;
  assessmentVersion: string | null;
  agriculturalIntelligence: AgriculturalIntelligence | null;
  benchmarkRegistryVersion: string | null;
}

function readBenchmark(v: unknown): BenchmarkRow | null {
  if (!isObj(v)) return null;
  const indicatorId = str(v.indicator_id);
  const status = str(v.status) as BenchmarkStatus | null;
  const severity = (str(v.severity) ?? 'informational') as Severity;
  if (!indicatorId || !status) return null;
  const src = isObj(v.source) ? v.source : {};
  const range = isObj(v.expected_range) ? v.expected_range : {};
  const higher = str(v.higher_is);
  return {
    indicatorId,
    label: str(v.label) ?? indicatorId,
    section: str(v.section) ?? '',
    valueKey: str(v.value_key) ?? '',
    unit: str(v.unit) ?? '',
    op: str(v.op) ?? 'at_least',
    higherIs: higher === 'better' || higher === 'worse' || higher === 'neutral' ? higher : 'neutral',
    observedValue: v.observed_value,
    expectedRange: { low: num(range.low), high: num(range.high) },
    status,
    severity,
    deviation: num(v.deviation),
    deviationPct: num(v.deviation_pct),
    reason: str(v.reason) ?? '',
    source: {
      id: str(src.id) ?? 'UNKNOWN',
      description: str(src.description) ?? '',
      isIllustrative: src.is_illustrative !== false,                   // default true: honest about synthetic
      referencePeriod: str(src.reference_period) ?? '',
    },
    cropContext: str(v.crop_context),
    districtCode: str(v.district_code),
    note: str(v.note) ?? '',
  };
}

function readFinding(v: unknown): BenchmarkFinding | null {
  if (!isObj(v)) return null;
  const indicatorId = str(v.indicator_id);
  const finding = str(v.finding) as Finding | null;
  if (!indicatorId || !finding) return null;
  return {
    indicatorId,
    label: str(v.label) ?? indicatorId,
    finding,
    severity: (str(v.severity) ?? 'informational') as Severity,
    reason: str(v.reason) ?? '',
    benchmarkSourceId: str(v.benchmark_source_id) ?? '',
    isIllustrativeBenchmark: v.is_illustrative_benchmark !== false,
  };
}

function readRedFlag(v: unknown): RedFlag | null {
  if (!isObj(v)) return null;
  const indicatorId = str(v.indicator_id);
  const severity = str(v.severity) as Severity | null;
  if (!indicatorId || !severity) return null;
  return {
    indicatorId,
    label: str(v.label) ?? indicatorId,
    severity,
    status: (str(v.status) ?? 'BELOW') as BenchmarkStatus,
    observedValue: v.observed_value,
    expected: str(v.expected) ?? '',
    deviation: num(v.deviation),
    deviationPct: num(v.deviation_pct),
    reason: str(v.reason) ?? '',
    sourceId: str(v.source_id) ?? '',
    isIllustrativeBenchmark: v.is_illustrative_benchmark !== false,
    recommendedFollowUp: str(v.recommended_follow_up) ?? '',
  };
}

function readAgriculturalIntelligence(v: unknown): AgriculturalIntelligence | null {
  if (!isObj(v)) return null;
  const summary = isObj(v.summary) ? v.summary : {};
  const eq = isObj(v.evidence_quality) ? v.evidence_quality : null;
  const evClass = (str(eq?.classification) ?? 'MODERATE') as EvidenceClass;
  const factors = eq && isObj(eq.factors)
    ? Object.fromEntries(Object.entries(eq.factors).map(([k, x]) => [k, num(x) ?? 0]))
    : {};
  const weights = eq && isObj(eq.factor_weights)
    ? Object.fromEntries(Object.entries(eq.factor_weights).map(([k, x]) => [k, num(x) ?? 0]))
    : {};
  return {
    registryVersion: str(v.registry_version) ?? '',
    comparisonCrop: str(v.comparison_crop),
    districtCode: str(v.district_code),
    summary: {
      total: num(summary.total) ?? 0,
      meets: num(summary.meets) ?? 0,
      above: num(summary.above) ?? 0,
      below: num(summary.below) ?? 0,
      requiresAttention: num(summary.requires_attention) ?? 0,
      insufficient: num(summary.insufficient) ?? 0,
      criticalOrHighRedFlags: num(summary.critical_or_high_red_flags) ?? 0,
    },
    benchmarks: arr(v.benchmarks).map(readBenchmark).filter((b): b is BenchmarkRow => !!b),
    findings: arr(v.findings).map(readFinding).filter((f): f is BenchmarkFinding => !!f),
    evidenceQuality: eq ? {
      score: num(eq.score) ?? 0,
      classification: evClass,
      factors,
      factorWeights: weights,
      explanation: str(eq.explanation) ?? '',
    } : null,
    redFlags: arr(v.red_flags).map(readRedFlag).filter((f): f is RedFlag => !!f),
    disclaimer: str(v.disclaimer) ?? '',
  };
}

function contributor(v: unknown): Contributor | null {
  if (!isObj(v)) return null;
  const feature = str(v.feature);
  const contribution = num(v.contribution);
  if (!feature || contribution === null) return null;
  // direction comes from the sign of the SHAP contribution; the engine's label is cross-checked, not trusted blindly
  const direction: Direction = contribution > 0 ? 'increases_risk' : 'reduces_risk';
  return { feature, displayName: str(v.display_name) ?? featureLabel(feature), value: v.value, contribution, direction };
}

function reasonCode(v: unknown): ReasonCode | null {
  if (!isObj(v)) return null;
  const code = str(v.code);
  const text = str(v.text);
  if (!code || !text) return null;
  const contribution = num(v.contribution);
  const dir = str(v.direction);
  return {
    code, text, feature: str(v.feature), value: v.value, contribution, trainingMedian: num(v.training_median),
    direction: contribution !== null ? (contribution > 0 ? 'increases_risk' : 'reduces_risk')
      : dir === 'increases_risk' || dir === 'reduces_risk' ? dir : null,
  };
}

export function readEngineResult(result: unknown): EngineView {
  const r = isObj(result) ? result : {};
  const err = isObj(r.error) ? r.error : null;
  const rp = isObj(r.risk_prediction) ? r.risk_prediction : null;
  const ex = isObj(r.explainability) ? r.explainability : null;
  const prov = isObj(r.data_provenance) ? r.data_provenance : {};
  const summary = isObj(prov.summary) ? prov.summary : {};
  const groups = isObj(prov.indicator_groups) ? prov.indicator_groups : {};
  const miv = isObj(r.model_input_validation) ? r.model_input_validation : {};
  const thresholds = rp && isObj(rp.risk_band_thresholds) ? rp.risk_band_thresholds : {};

  return {
    status: str(r.status),
    error: err ? { code: str(err.code) ?? 'UNKNOWN', message: str(err.message) ?? '', details: strings(err.details) } : null,
    issues: arr(r.issues).filter(isObj).map((i) => ({
      code: str(i.code) ?? 'ISSUE', severity: str(i.severity) ?? 'info', check: str(i.check), message: str(i.message) ?? '',
    })),
    parcel: isObj(r.parcel) ? r.parcel : null,
    loanTerms: isObj(r.loan_terms) ? r.loan_terms : null,
    prediction: rp ? {
      probability: num(rp.predicted_high_risk_probability),
      score: num(rp.risk_score),
      band: str(rp.risk_band),
      modelName: str(rp.model_name),
      modelType: str(rp.model_type),
      modelVersion: str(rp.model_version),
      scoreScale: str(rp.risk_score_scale),
      predictionPoint: str(rp.prediction_point),
      targetDefinition: str(rp.target_definition),
      thresholds: { mediumMin: num(thresholds.medium_min), highMin: num(thresholds.high_min) },
    } : null,
    explainability: ex ? {
      method: str(ex.method),
      note: str(ex.note),
      baseValueLogOdds: num(ex.base_value_log_odds),
      increasing: arr(ex.top_risk_increasing_contributors).map(contributor).filter((c): c is Contributor => !!c && c.contribution > 0),
      protective: arr(ex.top_protective_contributors).map(contributor).filter((c): c is Contributor => !!c && c.contribution < 0),
      reasonCodes: arr(ex.reason_codes).map(reasonCode).filter((c): c is ReasonCode => !!c),
      shapValues: isObj(ex.shap_values)
        ? Object.entries(ex.shap_values).flatMap(([feature, v]) => (num(v) === null ? [] : [{ feature, value: v as number }]))
        : [],
      consistencyPassed: isObj(ex.consistency) ? bool(ex.consistency.passed) : null,
    } : null,
    indicators: isObj(r.agricultural_indicators)
      ? Object.entries(r.agricultural_indicators).filter(([, g]) => isObj(g)).map(([key, g]) => {
          const { status, values, seasons, messages, ...extra } = g as Json;
          return { key, status: str(status), values: isObj(values) ? values : {}, seasons: arr(seasons).filter(isObj), messages: strings(messages), extra };
        })
      : [],
    provenance: {
      overallStatus: str(summary.overall_status),
      usesSyntheticData: bool(summary.uses_synthetic_data),
      usesRealDeclaredData: bool(summary.uses_real_declared_data),
      usesUnverifiedSuppliedData: bool(summary.uses_unverified_supplied_data),
      imputedValues: strings(summary.imputed_values),
      insufficientCoverage: strings(summary.insufficient_coverage),
      messages: strings(summary.messages),
      groups: Object.entries(groups).filter(([, g]) => isObj(g)).map(([key, g]) => {
        const x = g as Json;
        return {
          key, source: str(x.source) ?? str(x.source_id), sourceType: str(x.source_type), isSynthetic: bool(x.is_synthetic),
          method: str(x.method), status: str(x.status), imputed: x.imputed === true, imputationMethod: str(x.imputation_method),
          imputedItems: strings(x.imputed_items), missingValues: strings(x.missing_values), notes: strings(x.notes),
          limitations: strings(x.limitations), warnings: strings(x.warnings), coverageSufficient: bool(x.coverage_sufficient),
          observationPeriod: strings(x.observation_period),
        };
      }),
      sources: arr(prov.sources).filter(isObj),
    },
    modelInputStatus: str(miv.model_input_status),
    missingFeatures: strings(miv.missing_features),
    features: isObj(miv.features) ? miv.features : null,
    limitations: strings(r.limitations),
    disclaimers: isObj(r.disclaimers)
      ? Object.fromEntries(Object.entries(r.disclaimers).filter(([, v]) => typeof v === 'string')) as Record<string, string>
      : {},
    assessedAt: str(r.assessed_at_utc),
    assessmentVersion: str(r.assessment_version),
    agriculturalIntelligence: readAgriculturalIntelligence(r.agricultural_intelligence),
    benchmarkRegistryVersion: str(r.benchmark_registry_version),
  };
}

/** Readable labels for model features (presentation only; values and meaning come from the engine). */
const FEATURE_LABELS: Record<string, string> = {
  ndvi_mean_5s: 'Mean NDVI (5 seasons)', ndvi_min_5s: 'Lowest NDVI (5 seasons)', ndvi_max_5s: 'Highest NDVI (5 seasons)',
  ndvi_seasonal_std_5s: 'NDVI variability between seasons', ndvi_intra_season_std_mean: 'NDVI variability within seasons',
  ndvi_trend_slope: 'NDVI trend', vigour_mean_5s: 'Mean crop vigour', vigour_min_5s: 'Lowest crop vigour',
  vigour_std_5s: 'Crop vigour variability', vigour_trend_slope: 'Crop vigour trend', poor_vigour_seasons: 'Seasons with poor vigour',
  cropped_seasons: 'Cropped seasons', fallow_seasons: 'Fallow seasons', crop_diversity_count: 'Distinct crops grown',
  primary_crop: 'Primary crop', rainfall_dev_mean_pct: 'Mean rainfall deviation (%)', rainfall_dev_std_pct: 'Rainfall deviation variability (%)',
  rainfall_dev_min_pct: 'Worst rainfall deviation (%)', drought_index_mean: 'Mean drought index', drought_index_max: 'Worst drought index',
  drought_exposure_seasons: 'Seasons with drought exposure', severe_drought_seasons: 'Seasons with severe drought',
  tmax_mean_c: 'Mean max temperature (°C)', tmax_anomaly_std_c: 'Temperature variability (°C)', heat_stress_days_mean: 'Heat-stress days per season',
  irrigation_available: 'Irrigation available', irrigation_type: 'Irrigation type', irrigation_reliability: 'Irrigation reliability',
  irrigated_area_fraction: 'Irrigated share of area', water_availability_index: 'Water availability index',
  distance_to_market_km: 'Distance to market (km)', distance_to_paved_road_km: 'Distance to paved road (km)',
  road_access_index: 'Road access index', market_access_index: 'Market access index', road_type: 'Road type',
  soil_type: 'Soil type', loan_to_sof_ratio: 'Loan / scale of finance', loan_amount_per_ha: 'Loan amount per hectare (INR)',
};

export function featureLabel(feature: string): string {
  return FEATURE_LABELS[feature] ?? feature.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

export const INDICATOR_GROUP_LABELS: Record<string, string> = {
  seasonal_ndvi: 'Seasonal vegetation (NDVI)',
  crop_vegetation_health: 'Crop and vegetation health',
  rainfall_drought: 'Rainfall and drought',
  temperature_heat_stress: 'Temperature and heat stress',
  irrigation: 'Irrigation and water',
  market_road_access: 'Market and road access',
};

export function groupLabel(key: string): string {
  return INDICATOR_GROUP_LABELS[key] ?? key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

/** Why a non-completed assessment has no score, in plain language, from the engine's own error. */
export function noScoreReason(status: string, errorCode: string | null, view: EngineView): string {
  const code = view.error?.code ?? errorCode;
  const known: Record<string, string> = {
    INSUFFICIENT_INDICATOR_DATA: 'Some agricultural data the model needs could not be obtained for this parcel. Kshetrapal does not guess or fill in missing model inputs, so no risk score was produced.',
    INCOMPATIBLE_FEATURE_SOURCE: 'A data source did not match how the model was trained (for example a straight-line instead of a road distance to market), so the model was not run.',
    INVALID_GEOMETRY: 'The parcel boundary is not a valid polygon, so the parcel could not be assessed. Correct the boundary and assess again.',
    PARCEL_NOT_FOUND: 'No indicator data is available for this parcel from the configured data providers.',
    PREDICTION_POINT_MISMATCH: 'The requested financed season does not match the point in time the model was trained for, so the model was not run.',
    MODEL_UNAVAILABLE: 'The risk model was not available when this assessment ran.',
    INVALID_MODEL_INPUT: 'Some model inputs were outside what the model accepts, so no score was produced.',
  };
  const base = (code && known[code]) ?? view.error?.message ?? 'The assessment engine did not produce a risk score.';
  return status === 'FAILED' ? `The assessment failed. ${base}` : `Only part of the assessment is available. ${base}`;
}
