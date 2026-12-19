import { AlertTriangle, Banknote, CheckCircle2, Percent } from 'lucide-react';
import { formatInr } from '../../lib/format';
import { type LoanSanctionPlan, type SanctionOption } from '../../lib/loanSanction';
import { Badge } from '../ui/Badge';
import { cx } from '../ui/cx';

interface Props {
  plan: LoanSanctionPlan;
  selectedOptionId: string;
  onSelectOption: (option: SanctionOption) => void;
}

export function LoanSanctionRecommendation({ plan, selectedOptionId, onSelectOption }: Props) {
  const selected = plan.options.find((o) => o.id === selectedOptionId) ?? plan.options[0];
  const barTone =
    plan.riskBand === 'Low'
      ? 'bg-emerald-600'
      : plan.riskBand === 'Medium'
        ? 'bg-amber-500'
        : 'bg-rose-600';

  return (
    <section
      aria-labelledby="loan-sanction-heading"
      className="space-y-4 rounded-xl border border-line bg-surface/60 p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h4 id="loan-sanction-heading" className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Banknote className="size-4 text-brand-700" aria-hidden />
            AI Loan Sanction &amp; Risk-Adjusted Split
          </h4>
          <p className="mt-0.5 text-xs text-ink-soft">{plan.rationale}</p>
        </div>
        <Badge tone={plan.riskBand === 'Low' ? 'low' : plan.riskBand === 'Medium' ? 'medium' : 'high'}>
          Risk {plan.riskScore}/100 · {plan.riskBand}
        </Badge>
      </div>

      {/* Asked vs AI Deserved Summary */}
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-lg border border-line bg-panel p-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">Asked loan amount</p>
          <p className="mt-1 text-base font-semibold text-ink">{formatInr(plan.askedAmountInr)}</p>
        </div>
        <div className="rounded-lg border border-brand-500/40 bg-brand-50/40 p-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-brand-800">AI deserved amount</p>
          <p className="mt-1 text-base font-semibold text-brand-900">
            {formatInr(plan.deservedAmountInr)}{' '}
            <span className="text-xs font-medium text-brand-700">({plan.recommendedPercentage}%)</span>
          </p>
        </div>
        <div className="rounded-lg border border-line bg-panel p-3">
          <p className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">Risk holdback</p>
          <p className="mt-1 text-base font-semibold text-ink">
            {formatInr(plan.holdbackAmountInr)}{' '}
            <span className="text-xs font-normal text-ink-soft">({plan.holdbackPercentage}%)</span>
          </p>
        </div>
      </div>

      {/* Automatic Percentage-Wise Split Bar */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <span className="flex items-center gap-1 font-medium text-ink">
            <Percent className="size-3.5 text-brand-700" aria-hidden />
            Automatic percentage split: {plan.recommendedPercentage}% sanctionable / {plan.holdbackPercentage}% holdback
          </span>
          {!plan.fullApprovalAllowed && (
            <span className="flex items-center gap-1 font-medium text-risk-high">
              <AlertTriangle className="size-3.5" aria-hidden />
              Full 100% approval not recommended
            </span>
          )}
        </div>
        <div
          className="flex h-2.5 w-full overflow-hidden rounded-full bg-line"
          role="img"
          aria-label={`${plan.recommendedPercentage}% recommended sanction, ${plan.holdbackPercentage}% risk holdback`}
        >
          <div className={cx('h-full transition-all', barTone)} style={{ width: `${plan.recommendedPercentage}%` }} />
        </div>
      </div>

      {/* Administrator / Officer Amount Options */}
      <fieldset className="space-y-2">
        <legend className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
          Select sanction amount option (final call)
        </legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {plan.options.map((opt) => {
            const active = selected?.id === opt.id;
            return (
              <label
                key={opt.id}
                className={cx(
                  'flex cursor-pointer items-start gap-2.5 rounded-lg border p-2.5 text-xs transition-colors focus-within:ring-2 focus-within:ring-brand-500/30',
                  active ? 'border-brand-600 bg-brand-50' : 'border-line-strong bg-panel hover:bg-surface',
                )}
              >
                <input
                  type="radio"
                  name="sanctionAmountOption"
                  value={opt.id}
                  checked={active}
                  onChange={() => onSelectOption(opt)}
                  className="mt-0.5 accent-brand-700"
                />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-1.5 font-semibold text-ink">
                    <span>{formatInr(opt.amountInr)}</span>
                    <span className="font-medium text-ink-soft">({opt.percentage}%)</span>
                    {opt.recommended && (
                      <span className="inline-flex items-center gap-0.5 rounded bg-brand-100 px-1.5 py-0.5 text-[10px] font-semibold text-brand-800">
                        <CheckCircle2 className="size-2.5" aria-hidden />
                        AI Pick
                      </span>
                    )}
                  </span>
                  <span className="mt-0.5 block text-[11px] text-ink-muted">{opt.note}</span>
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>
    </section>
  );
}
