import type { RiskBand } from '../api/types';

export interface SanctionOption {
  id: string;
  percentage: number;
  amountInr: number;
  label: string;
  recommended: boolean;
  note: string;
}

export interface LoanSanctionPlan {
  askedAmountInr: number;
  riskScore: number;
  riskBand: RiskBand;
  recommendedPercentage: number;
  holdbackPercentage: number;
  deservedAmountInr: number;
  holdbackAmountInr: number;
  fullApprovalAllowed: boolean;
  rationale: string;
  options: SanctionOption[];
}

function roundInr(amount: number): number {
  return Math.round(amount);
}

/**
 * Computes the AI-recommended percentage-wise loan split and selectable sanction
 * amount options based on the asked loan amount and the model's risk factor.
 *
 * Higher risk reduces the deserved sanction percentage so high-risk applications
 * are not recommended for full 100% approval.
 */
export function computeLoanSanctionPlan(
  askedAmountInr: number,
  riskScore: number,
  riskBand: RiskBand,
): LoanSanctionPlan {
  const safeAsked = Math.max(0, askedAmountInr);
  const score = Math.min(100, Math.max(0, riskScore));

  let recommendedPercentage: number;
  let fullApprovalAllowed: boolean;
  let rationale: string;
  let splitPercentages: number[];

  if (riskBand === 'Low') {
    recommendedPercentage = score <= 20 ? 100 : 90;
    fullApprovalAllowed = true;
    rationale =
      score <= 20
        ? 'Low risk factor supports full sanction (100%) of the asked loan amount.'
        : 'Low risk factor with minor caution supports 90% sanction of the asked amount.';
    splitPercentages = [100, 90, 75, 50];
  } else if (riskBand === 'Medium') {
    recommendedPercentage = score <= 50 ? 75 : 60;
    fullApprovalAllowed = false;
    rationale =
      'Medium risk factor restricts full approval; AI recommends a partial risk-adjusted sanction split.';
    splitPercentages = [75, 60, 50, 40, 100];
  } else {
    recommendedPercentage = score <= 80 ? 40 : 25;
    fullApprovalAllowed = false;
    rationale =
      'High risk factor: full loan approval is not recommended. AI limits the deserved sanction to a conservative percentage split.';
    splitPercentages = [40, 25, 15, 50, 0];
  }

  if (!splitPercentages.includes(recommendedPercentage)) {
    splitPercentages = [recommendedPercentage, ...splitPercentages];
  }

  const deservedAmountInr = roundInr((safeAsked * recommendedPercentage) / 100);
  const holdbackPercentage = 100 - recommendedPercentage;
  const holdbackAmountInr = Math.max(0, roundInr(safeAsked - deservedAmountInr));

  const options: SanctionOption[] = splitPercentages.map((pct) => {
    const amountInr = roundInr((safeAsked * pct) / 100);
    const recommended = pct === recommendedPercentage;
    let label = `${pct}% of asked`;
    let note = 'Partial risk-adjusted sanction';
    if (pct === 100) {
      label = '100% (Full asked)';
      note = fullApprovalAllowed ? 'Full sanction within risk appetite' : 'Exceeds AI risk limit (requires override justification)';
    } else if (pct === 0) {
      label = '0% (No sanction)';
      note = 'Zero sanction / decline exposure';
    } else if (recommended) {
      note = 'AI deserved amount based on risk factor';
    }
    return {
      id: `pct-${pct}`,
      percentage: pct,
      amountInr,
      label,
      recommended,
      note,
    };
  });

  return {
    askedAmountInr: safeAsked,
    riskScore: score,
    riskBand,
    recommendedPercentage,
    holdbackPercentage,
    deservedAmountInr,
    holdbackAmountInr,
    fullApprovalAllowed,
    rationale,
    options,
  };
}
