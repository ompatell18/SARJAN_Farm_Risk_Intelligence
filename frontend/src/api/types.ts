/**
 * TypeScript mirrors of the Java Core API DTOs (services/core-api/src/main/java/com/kshetrapal/coreapi/dto).
 * Field names and optionality follow the Java records exactly. The engine `result` is typed separately in
 * lib/engine.ts because the backend passes it through without a fixed schema.
 */

export type Role = 'ADMIN' | 'LOAN_OFFICER' | 'CREDIT_MANAGER' | 'RISK_ANALYST';
export const ALL_ROLES: readonly Role[] = ['ADMIN', 'LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST'];

export type AssessmentStatus = 'COMPLETED' | 'PARTIALLY_AVAILABLE' | 'FAILED';
export type RiskBand = 'Low' | 'Medium' | 'High';
export type DecisionType = 'APPROVE' | 'REJECT' | 'REFER_FOR_REVIEW' | 'REQUEST_MORE_INFORMATION';
export const DECISION_TYPES: readonly DecisionType[] = ['APPROVE', 'REJECT', 'REFER_FOR_REVIEW', 'REQUEST_MORE_INFORMATION'];
export type SoilType = 'ALLUVIAL' | 'BLACK_COTTON' | 'RED_LATERITE' | 'ARID_SANDY';
export const SOIL_TYPES: readonly SoilType[] = ['ALLUVIAL', 'BLACK_COTTON', 'RED_LATERITE', 'ARID_SANDY'];
export const FINANCED_CROPS = ['RICE', 'WHEAT', 'COTTON', 'SOYBEAN', 'MAIZE', 'GROUNDNUT', 'PIGEON_PEA', 'PEARL_MILLET',
  'SORGHUM', 'MUSTARD', 'CHICKPEA'] as const;
export type FinancedCrop = (typeof FINANCED_CROPS)[number];
export const CROP_TYPES = [...FINANCED_CROPS, 'FALLOW'] as const;
export type CropType = (typeof CROP_TYPES)[number];
export const IRRIGATION_TYPES = ['CANAL', 'TUBEWELL', 'OPEN_WELL', 'DRIP_SPRINKLER', 'TANK', 'NONE'] as const;
export type IrrigationType = (typeof IRRIGATION_TYPES)[number];
export const ROAD_TYPES = ['PAVED_ALL_WEATHER', 'GRAVEL', 'KUCHCHA'] as const;
export type RoadType = (typeof ROAD_TYPES)[number];
export const HISTORY_SEASONS = ['KHARIF_2021', 'RABI_2021_22', 'KHARIF_2022', 'RABI_2022_23', 'KHARIF_2023'] as const;
export type HistorySeasonId = (typeof HISTORY_SEASONS)[number];
export type DataMode = 'AUTO' | 'SYNTHETIC_DEMONSTRATION' | 'REAL_SUPPLIED';
export type AuditOutcome = 'SUCCESS' | 'FAILURE' | 'DENIED';
export const AUDIT_EVENT_TYPES = ['PARCEL_REGISTERED', 'ASSESSMENT_CREATED', 'ASSESSMENT_ENGINE_FAILURE',
  'OFFICER_DECISION_RECORDED', 'ACCESS_DENIED'] as const;
export type AuditEventType = (typeof AUDIT_EVENT_TYPES)[number];

/** GET /api/v1/me */
export interface CurrentUser {
  subject: string;
  username: string | null;
  roles: Role[];
  tokenExpiresAt: string | null;
}

/** POST /api/v1/parcels body (RegisterParcelRequest). */
export interface RegisterParcelRequest {
  parcelId: string;
  boundaryWkt: string;
  recordedAreaHa?: number;
  stateName?: string;
  districtName?: string;
  villageName?: string;
  soilType?: SoilType;
}

export interface ParcelResponse {
  parcelId: string;
  crs: string;
  boundaryWkt: string;
  centroid: { lon: number; lat: number };
  geodesicAreaHa: number;
  recordedAreaHa: number | null;
  location: { stateName: string | null; districtName: string | null; villageName: string | null };
  soilType: SoilType | null;
  createdAt: string;
  updatedAt: string;
}

/** LoanTermsRequest: loanAmountInr plus loanToSofRatio and/or scaleOfFinanceInrHa. */
export interface LoanTermsRequest {
  loanAmountInr: number;
  loanToSofRatio?: number;
  scaleOfFinanceInrHa?: number;
  financedCrop?: FinancedCrop;
  financedSeason?: string;
}

export interface NdviSeasonInput {
  seasonId: HistorySeasonId;
  ndviMean?: number;
  ndviMin?: number;
  ndviMax?: number;
  ndviStd?: number;
  validObservations?: number;
  imputed?: boolean;
  observationDate?: string;
  dataSource?: string;
}

export interface CropSeasonInput {
  seasonId: HistorySeasonId;
  cropType: CropType;
  vigourIndex?: number;
  observationDate?: string;
  dataSource?: string;
}

export interface WeatherSeasonInput {
  seasonId: HistorySeasonId;
  rainfallMm?: number;
  rainfallNormalMm?: number;
  rainfallDeviationPct?: number;
  tmaxMeanC?: number;
  tmaxAnomalyC?: number;
  heatStressDays?: number;
  droughtIndex?: number;
  droughtSeverityLevel?: number;
  rainfallImputed?: boolean;
  rainfallUnit?: 'mm';
  temperatureUnit?: 'celsius';
  observationDate?: string;
  dataSource?: string;
}

export interface IrrigationInput {
  irrigationAvailable: boolean;
  irrigationType: IrrigationType;
  irrigationReliability: number;
  irrigatedAreaFraction: number;
  waterAvailabilityIndex?: number;
  irrigationSource?: string;
  observationDate?: string;
  dataSource?: string;
}

export interface MarketInput {
  distanceToMarketKm?: number;
  distanceToPavedRoadKm?: number;
  roadType?: RoadType;
  roadAccessIndex?: number;
  marketAccessIndex?: number;
  distanceToMarketMethod?: 'road_network' | 'straight_line';
  marketAvailable?: boolean;
  distanceUnit?: 'km';
  observationDate?: string;
  dataSource?: string;
}

export interface AgriculturalIndicatorsRequest {
  schemaVersion?: '1.0';
  dataSource?: string;
  observationTimestamp?: string;
  vegetation?: {
    ndviSeasons?: NdviSeasonInput[];
    cropSeasons?: CropSeasonInput[];
    ndviUnit?: 'ndvi_index';
    observationDate?: string;
    dataSource?: string;
  };
  weather?: {
    weatherSeasons?: WeatherSeasonInput[];
    rainfallUnit?: 'mm';
    temperatureUnit?: 'celsius';
    observationDate?: string;
    dataSource?: string;
  };
  droughtWater?: {
    waterAvailabilityIndex?: number;
    observationDate?: string;
    dataSource?: string;
  };
  irrigation?: IrrigationInput;
  market?: MarketInput;
}

/** POST /api/v1/assessments body: exactly one of loanTerms or applicationId. */
export interface CreateAssessmentRequest {
  parcelId: string;
  applicationId?: string;
  loanTerms?: LoanTermsRequest;
  dataMode?: DataMode;
  agriculturalIndicators?: AgriculturalIndicatorsRequest;
}

export interface RiskSummary {
  probability: number;
  score: number;
  band: RiskBand;
  modelVersion: string;
}

export interface DecisionResponse {
  decisionId: string;
  assessmentId: string;
  decision: DecisionType;
  override: boolean;
  overrideReason: string | null;
  comments: string;
  officerId: string;
  officerUsername: string | null;
  officerRoles: Role[];
  officerVerified: boolean;
  decidedAt: string;
}

export interface AssessmentResponse {
  assessmentId: string;
  applicationId: string | null;
  parcelId: string;
  status: AssessmentStatus;
  errorCode: string | null;
  risk: RiskSummary | null;
  usesSyntheticData: boolean | null;
  decisionSupportOnly: boolean;
  notice: string;
  disclaimers: Record<string, string> | null;
  officerDecision: DecisionResponse | null;
  createdAt: string;
  result: unknown;
}

export interface AssessmentSummary {
  assessmentId: string;
  applicationId: string | null;
  parcelId: string;
  status: AssessmentStatus;
  errorCode: string | null;
  risk: RiskSummary | null;
  usesSyntheticData: boolean | null;
  hasOfficerDecision: boolean;
  createdAt: string;
}

/** POST /api/v1/assessments/{id}/decision body. officerId is deprecated and never sent by this app. */
export interface RecordDecisionRequest {
  decision: DecisionType;
  comments: string;
  overrideReason?: string;
}

export interface AuditEventResponse {
  eventId: string;
  eventType: AuditEventType | string;
  entityType: string;
  entityId: string;
  actorId: string;
  actorVerified: boolean;
  actorRoles: Role[];
  outcome: AuditOutcome | null;
  requestId: string | null;
  details: unknown;
  occurredAt: string;
}

export interface PageResponse<T> {
  items: T[];
  page: number;
  size: number;
  totalElements: number;
  totalPages: number;
}

export interface AssessmentFilters {
  parcelId?: string;
  /** One status, or several comma-separated (e.g. "COMPLETED,PARTIALLY_AVAILABLE"). */
  status?: AssessmentStatus | `${AssessmentStatus},${AssessmentStatus}`;
  /** true: only assessments with a recorded officer decision; false: only those without one. */
  hasDecision?: boolean;
  riskBand?: RiskBand;
  modelVersion?: string;
  applicationId?: string;
  from?: string;
  to?: string;
  page?: number;
  size?: number;
}

export interface DecisionFilters {
  officerId?: string;
  decision?: DecisionType;
  override?: boolean;
  from?: string;
  to?: string;
  page?: number;
  size?: number;
}

export interface AuditFilters {
  eventType?: AuditEventType;
  actorId?: string;
  entityType?: string;
  entityId?: string;
  outcome?: AuditOutcome;
  from?: string;
  to?: string;
  page?: number;
  size?: number;
}

/** Engine model metadata, passed through unchanged by GET /api/v1/model-info. */
export interface ModelInfo {
  model_name?: string;
  model_version: string;
  model_type?: string;
  algorithm?: string;
  trained_at_utc?: string;
  training_dataset?: Record<string, unknown>;
  feature_count?: number;
  feature_names?: string[];
  prediction_point?: string;
  target_definition?: string;
  classification_threshold?: number;
  risk_bands?: Record<string, string>;
  split?: Record<string, unknown>;
  evaluation_metrics?: Record<string, Record<string, unknown>>;
  model_selection?: Record<string, unknown>;
  synthetic_data_warning?: string;
  decision_support_notice?: string;
}
