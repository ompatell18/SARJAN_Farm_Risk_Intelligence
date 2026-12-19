/**
 * Tier-1 OpenAI narrative API bindings.
 *
 * Mirrors the Core API's /api/v1/narrative/* passthrough. Nothing here ever calls OpenAI directly:
 * the browser always talks to the Java core-api, which forwards to the Python engine. Types match
 * the engine's NarrativeResponse / NarrativeHealthResponse shape (snake_case preserved from JSON).
 */

import type { ApiClient } from './client';

export type NarrativeKind = 'brief' | 'draft_comment' | 'override_coach' | 'farmer_letter';

export type FarmerLetterLanguage = 'en' | 'hi' | 'gu' | 'mr';

export const FARMER_LETTER_LANGUAGES: readonly FarmerLetterLanguage[] = ['en', 'hi', 'gu', 'mr'];
export const LANGUAGE_LABEL: Record<FarmerLetterLanguage, string> = {
  en: 'English',
  hi: 'हिंदी (Hindi)',
  gu: 'ગુજરાતી (Gujarati)',
  mr: 'मराठी (Marathi)',
};

export interface NarrativeMeta {
  kind: NarrativeKind;
  model: string;
  cached: boolean;
  prompt_tokens: number;
  completion_tokens: number;
  duration_ms: number;
  generated_at: number;
}

export interface NarrativeResponse {
  text: string;
  meta: NarrativeMeta;
}

export interface NarrativeHealth {
  enabled: boolean;
  model: string | null;
  cache_size: number;
}

export interface DraftCommentRequest {
  assessment: Record<string, unknown>;
  decision: string;
  officerNote?: string | null;
}

export interface OverrideCoachRequest {
  assessment: Record<string, unknown>;
  decision: string;
  officerReason?: string | null;
}

export type ReportAudience = 'officer' | 'farmer' | 'bank';

export const REPORT_AUDIENCES: readonly ReportAudience[] = ['officer', 'farmer', 'bank'];
export const AUDIENCE_LABEL: Record<ReportAudience, string> = {
  officer: 'Administrator / Officer',
  farmer: 'Farmer (applicant)',
  bank: 'Bank & Government',
};
export const AUDIENCE_DESCRIPTION: Record<ReportAudience, string> = {
  officer: 'Internal credit memorandum with risk, SHAP reasons, red flags and operations steps.',
  farmer: 'Plain-language explanation of the outcome and next steps, in the chosen language.',
  bank: 'Inter-institution decision statement for the sanctioning bank and government agency.',
};

export interface ReportRequest {
  assessment: Record<string, unknown>;
  decision: Record<string, unknown>;
  audience: ReportAudience;
  language: FarmerLetterLanguage;
}

export function narrativeEndpoints(api: ApiClient) {
  return {
    narrativeHealth: () => api.get<NarrativeHealth>('/api/v1/narrative/health'),
    brief: (assessment: Record<string, unknown>) =>
      api.post<NarrativeResponse>('/api/v1/narrative/brief', { assessment }).then((r) => r.data),
    draftComment: (body: DraftCommentRequest) =>
      api.post<NarrativeResponse>('/api/v1/narrative/draft-comment', body).then((r) => r.data),
    overrideCoach: (body: OverrideCoachRequest) =>
      api.post<NarrativeResponse>('/api/v1/narrative/override-coach', body).then((r) => r.data),
    farmerLetter: (assessment: Record<string, unknown>, language: FarmerLetterLanguage) =>
      api.post<NarrativeResponse>('/api/v1/narrative/farmer-letter', { assessment, language }).then((r) => r.data),
    report: (body: ReportRequest) =>
      api.post<NarrativeResponse>('/api/v1/narrative/report', body).then((r) => r.data),
  };
}

export type NarrativeEndpoints = ReturnType<typeof narrativeEndpoints>;
