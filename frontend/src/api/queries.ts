import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useApi } from './ApiProvider';
import type { AssessmentFilters, AuditFilters, CreateAssessmentRequest, DecisionFilters, RecordDecisionRequest,
  RegisterParcelRequest } from './types';
import type { DraftCommentRequest, FarmerLetterLanguage, OverrideCoachRequest, ReportRequest } from './narrative';

export const keys = {
  me: ['me'] as const,
  parcel: (id: string) => ['parcel', id] as const,
  assessment: (id: string) => ['assessment', id] as const,
  assessments: (f: AssessmentFilters) => ['assessments', f] as const,
  decisions: (f: DecisionFilters) => ['decisions', f] as const,
  audit: (f: AuditFilters) => ['audit', f] as const,
  model: ['model-info'] as const,
};

/** Identity and roles as the backend derived them from the token: the only source of roles in the UI. */
export function useCurrentUser() {
  const api = useApi();
  return useQuery({ queryKey: keys.me, queryFn: api.me, staleTime: 5 * 60_000 });
}

export function useParcel(parcelId: string | undefined) {
  const api = useApi();
  return useQuery({ queryKey: keys.parcel(parcelId ?? ''), queryFn: () => api.getParcel(parcelId!), enabled: !!parcelId });
}

export function useAssessment(id: string | undefined) {
  const api = useApi();
  return useQuery({ queryKey: keys.assessment(id ?? ''), queryFn: () => api.getAssessment(id!), enabled: !!id });
}

export function useAssessments(f: AssessmentFilters, enabled = true) {
  const api = useApi();
  return useQuery({ queryKey: keys.assessments(f), queryFn: () => api.listAssessments(f), placeholderData: keepPreviousData, enabled });
}

export function useDecisions(f: DecisionFilters, enabled = true) {
  const api = useApi();
  return useQuery({ queryKey: keys.decisions(f), queryFn: () => api.listDecisions(f), placeholderData: keepPreviousData, enabled });
}

export function useAuditEvents(f: AuditFilters, enabled = true) {
  const api = useApi();
  return useQuery({ queryKey: keys.audit(f), queryFn: () => api.listAuditEvents(f), placeholderData: keepPreviousData, enabled });
}

export function useModelInfo(enabled = true) {
  const api = useApi();
  return useQuery({ queryKey: keys.model, queryFn: api.modelInfo, staleTime: 10 * 60_000, enabled });
}

export function useRegisterParcel() {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: RegisterParcelRequest) => api.registerParcel(body),
    onSuccess: (p) => qc.setQueryData(keys.parcel(p.parcelId), p),
  });
}

export function useUpdateParcel() {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ parcelId, body }: { parcelId: string; body: RegisterParcelRequest }) => api.updateParcel(parcelId, body),
    onSuccess: (p) => qc.setQueryData(keys.parcel(p.parcelId), p),
  });
}

export function useCreateAssessment() {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ body, idempotencyKey }: { body: CreateAssessmentRequest; idempotencyKey: string }) =>
      api.createAssessment(body, idempotencyKey),
    onSuccess: ({ assessment }) => {
      qc.setQueryData(keys.assessment(assessment.assessmentId), assessment);
      void qc.invalidateQueries({ queryKey: ['assessments'] });
    },
  });
}

export function useRecordDecision(assessmentId: string) {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: RecordDecisionRequest) => api.recordDecision(assessmentId, body),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: keys.assessment(assessmentId) });
      void qc.invalidateQueries({ queryKey: ['assessments'] });
      void qc.invalidateQueries({ queryKey: ['decisions'] });
    },
  });
}

// ── Tier-1 narrative (OpenAI via core-api passthrough) ────────────────────────
// The health query drives whether the AI cards show up at all. A disabled service returns
// {enabled:false} and the UI hides every AI surface; an unreachable endpoint falls into onError
// and the UI likewise hides, so no AI card is ever shown without the backing service.

export function useNarrativeHealth() {
  const api = useApi();
  return useQuery({
    queryKey: ['narrative-health'] as const,
    queryFn: api.narrativeHealth,
    staleTime: 5 * 60_000,
    // A 503 or network error is just "disabled" to the UI; don't retry and don't throw.
    retry: false,
  });
}

export function useNarrativeBrief() {
  const api = useApi();
  return useMutation({ mutationFn: (assessment: Record<string, unknown>) => api.brief(assessment) });
}

export function useDraftComment() {
  const api = useApi();
  return useMutation({ mutationFn: (body: DraftCommentRequest) => api.draftComment(body) });
}

export function useOverrideCoach() {
  const api = useApi();
  return useMutation({ mutationFn: (body: OverrideCoachRequest) => api.overrideCoach(body) });
}

export function useFarmerLetter() {
  const api = useApi();
  return useMutation({
    mutationFn: ({ assessment, language }: {
      assessment: Record<string, unknown>; language: FarmerLetterLanguage;
    }) => api.farmerLetter(assessment, language),
  });
}

export function useDecisionReport() {
  const api = useApi();
  return useMutation({ mutationFn: (body: ReportRequest) => api.report(body) });
}
