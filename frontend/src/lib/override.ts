import type { AssessmentStatus, DecisionType, RiskBand } from '../api/types';

/**
 * Mirror of DecisionService.isOverride in the Java backend, used only to ask for the override reason up front.
 * The backend applies the same rule and is authoritative (422 OVERRIDE_REASON_REQUIRED).
 */
export function isOverride(status: AssessmentStatus, band: RiskBand | null | undefined, decision: DecisionType): boolean {
  if (decision !== 'APPROVE' && decision !== 'REJECT') return false;
  if (status !== 'COMPLETED') return true;
  return (decision === 'APPROVE' && band === 'High') || (decision === 'REJECT' && band === 'Low');
}

export function overrideExplanation(status: AssessmentStatus, band: RiskBand | null | undefined, decision: DecisionType): string {
  if (status !== 'COMPLETED') {
    return `Recording ${decision} on an assessment without a risk score counts as an override.`;
  }
  return `Recording ${decision} on a ${band} risk estimate counts as an override.`;
}
