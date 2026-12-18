import { CircleSlash } from 'lucide-react';
import type { AssessmentResponse } from '../../api/types';
import { readEngineResult, noScoreReason, type EngineView } from '../../lib/engine';
import { formatPercent } from '../../lib/format';
import { Alert } from '../ui/Feedback';
import { cx } from '../ui/cx';
import { RiskBandBadge, StatusBadge } from './Badges';

/**
 * The risk estimate. A score is shown ONLY when the backend returned `risk` for a COMPLETED assessment;
 * otherwise the engine's reason for withholding it is explained. Never phrased as approve / reject.
 */
export function RiskEstimate({ assessment, view }: { assessment: AssessmentResponse; view?: EngineView }) {
  const v = view ?? readEngineResult(assessment.result);
  const risk = assessment.status === 'COMPLETED' ? assessment.risk : null;
  if (!risk) {
    return (
      <div data-testid="no-score" className="flex gap-4 rounded-xl border border-dashed border-line-strong bg-surface p-5">
        <CircleSlash className="mt-0.5 size-6 shrink-0 text-ink-muted" aria-hidden />
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold text-ink">No risk score available</p>
            <StatusBadge status={assessment.status} />
          </div>
          <p className="mt-1 text-sm text-ink-soft">{noScoreReason(assessment.status, assessment.errorCode, v)}</p>
          {v.error?.details && v.error.details.length > 0 && (
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-ink-muted">{v.error.details.slice(0, 6).map((d) => <li key={d}>{d}</li>)}</ul>
          )}
          {(assessment.errorCode || v.error?.code) && (
            <p className="mt-2 text-xs text-ink-muted">Engine code: <code className="font-mono">{v.error?.code ?? assessment.errorCode}</code></p>
          )}
        </div>
      </div>
    );
  }
  const band = risk.band;
  const ring = band === 'High' ? 'border-risk-high/30 bg-risk-high-bg/40' : band === 'Medium' ? 'border-risk-medium/30 bg-risk-medium-bg/40' : 'border-risk-low/30 bg-risk-low-bg/40';
  const t = v.prediction?.thresholds;
  return (
    <div data-testid="risk-estimate" className={cx('rounded-xl border p-5', ring)}>
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
        <div>
          <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">Risk score</div>
          <div className="mt-1 flex items-baseline gap-1">
            <span className="text-4xl font-semibold tabular-nums text-ink" data-testid="risk-score">{risk.score}</span>
            <span className="text-sm text-ink-muted">/ 100</span>
          </div>
        </div>
        <div>
          <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">Risk band</div>
          <div className="mt-2"><RiskBandBadge band={band} /></div>
        </div>
        <div>
          <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">Estimated probability of serious delinquency</div>
          <div className="mt-1 text-xl font-semibold tabular-nums text-ink">{formatPercent(risk.probability)}</div>
        </div>
        <div>
          <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">Model version</div>
          <div className="mt-1 font-mono text-sm text-ink">{risk.modelVersion}</div>
        </div>
      </div>
      <p className="mt-4 text-sm text-ink-soft">
        {v.prediction?.scoreScale && <>Score scale: {v.prediction.scoreScale}. </>}
        {t?.mediumMin != null && t?.highMin != null && <>Bands: Low below {formatPercent(t.mediumMin, 0)}, Medium {formatPercent(t.mediumMin, 0)}–{formatPercent(t.highMin, 0)}, High from {formatPercent(t.highMin, 0)}. </>}
      </p>
      <Alert tone="info" className="mt-3">
        This is a risk estimate to support your judgement. It is not a loan approval or rejection; the decision is yours to record.
      </Alert>
    </div>
  );
}
