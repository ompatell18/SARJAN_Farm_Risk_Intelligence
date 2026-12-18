import { ArrowDownRight, ArrowUpRight } from 'lucide-react';
import type { Contributor, Explainability, ReasonCode } from '../../lib/engine';
import { featureLabel } from '../../lib/engine';
import { formatNumber } from '../../lib/format';
import { EmptyState } from '../ui/Feedback';

function Bar({ c, max }: { c: Contributor; max: number }) {
  const pct = max > 0 ? Math.max(4, Math.round((Math.abs(c.contribution) / max) * 100)) : 0;
  const up = c.direction === 'increases_risk';
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_120px] items-center gap-3 py-1.5 sm:grid-cols-[minmax(0,1fr)_200px]">
      <div className="min-w-0">
        <div className="truncate text-sm font-medium text-ink">{c.displayName}</div>
        <div className="text-xs text-ink-muted">Value: {formatNumber(c.value)}</div>
      </div>
      <div className="flex items-center gap-2">
        <div className="h-2 flex-1 rounded-full bg-surface" aria-hidden>
          <div className={up ? 'h-2 rounded-full bg-risk-high/70' : 'h-2 rounded-full bg-risk-low/70'} style={{ width: `${pct}%` }} />
        </div>
        <span className="w-14 text-right font-mono text-xs tabular-nums text-ink-soft">{c.contribution > 0 ? '+' : ''}{c.contribution.toFixed(3)}</span>
      </div>
    </li>
  );
}

/** SHAP contributors split by the sign of their contribution, plus the engine's reason codes. */
export function ExplanationPanel({ explainability }: { explainability: Explainability | null }) {
  if (!explainability) {
    return <EmptyState title="No explanation available">Explanations exist only for assessments that produced a risk score.</EmptyState>;
  }
  const max = Math.max(...[...explainability.increasing, ...explainability.protective].map((c) => Math.abs(c.contribution)), 0);
  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="inc-h">
          <h3 id="inc-h" className="mb-2 flex items-center gap-2 text-sm font-semibold text-risk-high">
            <ArrowUpRight className="size-4" aria-hidden /> Factors increasing risk
          </h3>
          {explainability.increasing.length === 0
            ? <p className="text-sm text-ink-muted">No risk-increasing factors were reported.</p>
            : <ul data-testid="risk-increasing">{explainability.increasing.map((c) => <Bar key={c.feature} c={c} max={max} />)}</ul>}
        </section>
        <section aria-labelledby="dec-h">
          <h3 id="dec-h" className="mb-2 flex items-center gap-2 text-sm font-semibold text-risk-low">
            <ArrowDownRight className="size-4" aria-hidden /> Protective factors (reduce risk)
          </h3>
          {explainability.protective.length === 0
            ? <p className="text-sm text-ink-muted">No protective factors were reported.</p>
            : <ul data-testid="risk-protective">{explainability.protective.map((c) => <Bar key={c.feature} c={c} max={max} />)}</ul>}
        </section>
      </div>
      <ReasonCodes codes={explainability.reasonCodes} />
      <p className="text-xs text-ink-muted">
        {explainability.method && <>Method: {explainability.method}. </>}
        {explainability.note}
        {explainability.consistencyPassed === false && <strong className="text-risk-high"> The engine's explanation consistency check did not pass.</strong>}
      </p>
    </div>
  );
}

export function ReasonCodes({ codes }: { codes: ReasonCode[] }) {
  if (codes.length === 0) return null;
  return (
    <section aria-labelledby="rc-h">
      <h3 id="rc-h" className="mb-2 text-sm font-semibold text-ink">Reason codes</h3>
      <ul className="divide-y divide-line rounded-lg border border-line">
        {codes.map((r) => (
          <li key={r.code + (r.feature ?? '')} className="flex flex-wrap items-start gap-3 px-4 py-2.5">
            <code className="mt-0.5 rounded bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-soft">{r.code}</code>
            <div className="min-w-0 flex-1">
              <p className="text-sm text-ink">{r.text}</p>
              <p className="text-xs text-ink-muted">
                {r.feature && <>{featureLabel(r.feature)}: {formatNumber(r.value)}</>}
                {r.trainingMedian != null && <> · typical (training median) {formatNumber(r.trainingMedian)}</>}
              </p>
            </div>
            {r.direction && (
              <span className={r.direction === 'increases_risk' ? 'text-xs font-medium text-risk-high' : 'text-xs font-medium text-risk-low'}>
                {r.direction === 'increases_risk' ? 'Increases risk' : 'Reduces risk'}
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
