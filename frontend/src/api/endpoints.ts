import { getDemoUser } from '../auth/demoRole';
import type { ApiClient } from './client';
import { narrativeEndpoints } from './narrative';
import type {
  AssessmentFilters, AssessmentResponse, AssessmentSummary, AuditEventResponse, AuditFilters, CreateAssessmentRequest,
  CurrentUser, DecisionFilters, DecisionResponse, ModelInfo, PageResponse, ParcelResponse, RecordDecisionRequest,
  RegisterParcelRequest,
} from './types';

const DEMO = import.meta.env.VITE_AUTH_MODE === 'demo';

/** In demo mode the identity service is bypassed: return the signed-in user from local state. */
function demoMe(): Promise<CurrentUser> {
  const u = getDemoUser();
  return Promise.resolve({ subject: u.subject, username: u.username, roles: u.roles, tokenExpiresAt: null });
}

/** Every Core API endpoint the web app uses (docs/06-security/04_authorization_matrix.md). */
export function endpoints(api: ApiClient) {
  return {
    ...narrativeEndpoints(api),
    me: () => (DEMO ? demoMe() : api.get<CurrentUser>('/api/v1/me')),
    registerParcel: (body: RegisterParcelRequest) => api.post<ParcelResponse>('/api/v1/parcels', body).then((r) => r.data),
    updateParcel: (parcelId: string, body: RegisterParcelRequest) =>
      api.put<ParcelResponse>(`/api/v1/parcels/${encodeURIComponent(parcelId)}`, body).then((r) => r.data),
    getParcel: (parcelId: string) => api.get<ParcelResponse>(`/api/v1/parcels/${encodeURIComponent(parcelId)}`),
    createAssessment: (body: CreateAssessmentRequest, idempotencyKey: string) =>
      api.post<AssessmentResponse>('/api/v1/assessments', body, { headers: { 'Idempotency-Key': idempotencyKey } })
        .then((r) => ({ assessment: r.data, created: r.status === 201 })),
    getAssessment: (id: string) => api.get<AssessmentResponse>(`/api/v1/assessments/${encodeURIComponent(id)}`),
    listAssessments: (f: AssessmentFilters = {}) =>
      api.get<PageResponse<AssessmentSummary>>('/api/v1/assessments', { query: { ...f } }),
    recordDecision: (assessmentId: string, body: RecordDecisionRequest) =>
      api.post<DecisionResponse>(`/api/v1/assessments/${encodeURIComponent(assessmentId)}/decision`, body).then((r) => r.data),
    listDecisions: (f: DecisionFilters = {}) => api.get<PageResponse<DecisionResponse>>('/api/v1/decisions', { query: { ...f } }),
    listAuditEvents: (f: AuditFilters = {}) =>
      api.get<PageResponse<AuditEventResponse>>('/api/v1/audit-events', { query: { ...f } }),
    modelInfo: () => api.get<ModelInfo>('/api/v1/model-info'),
  };
}

export type Endpoints = ReturnType<typeof endpoints>;
