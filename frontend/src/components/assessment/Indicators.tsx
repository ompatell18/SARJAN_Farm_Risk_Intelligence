import type { IndicatorGroup } from '../../lib/engine';
import { featureLabel, groupLabel } from '../../lib/engine';
import { formatNumber, humanize } from '../../lib/format';
import { Badge } from '../ui/Badge';
import { EmptyState } from '../ui/Feedback';

/** Agricultural indicator groups exactly as returned; a missing value reads "Not available", never 0. */
export function IndicatorsPanel({ groups, missingFeatures = [] }: { groups: IndicatorGroup[]; missingFeatures?: string[] }) {
  if (groups.length === 0) {
    return <EmptyState title="No agricultural indicators returned">The engine did not return indicator values for this assessment.</EmptyState>;
  }
  return (
    <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
      {groups.map((g) => (
        <section key={g.key} aria-labelledby={`ind-${g.key}`} className="rounded-lg border border-line p-4">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 id={`ind-${g.key}`} className="text-sm font-semibold text-ink">{groupLabel(g.key)}</h3>
            {g.status && <Badge tone={g.status === 'ok' ? 'brand' : 'medium'}>{humanize(g.status)}</Badge>}
          </div>
          {Object.keys(g.values).length === 0 ? (
            <p className="text-sm text-ink-muted">No values available.</p>
          ) : (
            <dl className="space-y-1.5">
              {Object.entries(g.values).map(([k, v]) => (
                <div key={k} className="flex items-baseline justify-between gap-3 text-sm">
                  <dt className="text-ink-soft">{featureLabel(k)}</dt>
                  <dd className={v === null || v === undefined ? 'text-ink-muted italic' : 'font-medium tabular-nums text-ink'}>
                    {typeof v === 'string' ? humanize(v) : formatNumber(v)}
                    {missingFeatures.includes(k) && <span className="ml-1 text-xs text-risk-medium">(missing)</span>}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          {g.seasons.length > 0 && <p className="mt-3 text-xs text-ink-muted">Based on {g.seasons.length} season record(s).</p>}
          {g.messages.length > 0 && <ul className="mt-2 list-disc pl-4 text-xs text-risk-medium">{g.messages.map((m) => <li key={m}>{m}</li>)}</ul>}
        </section>
      ))}
    </div>
  );
}
