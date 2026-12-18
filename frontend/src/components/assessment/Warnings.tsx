import type { EngineView } from '../../lib/engine';
import { humanize } from '../../lib/format';
import { Alert } from '../ui/Feedback';

const DISCLAIMER_TITLES: Record<string, string> = {
  synthetic_data: 'Synthetic training data',
  this_assessment: 'About this assessment',
  decision_support: 'Decision support only',
  model_performance: 'Model performance',
  not_an_automated_lending_decision: 'Not an automated lending decision',
};

export function WarningsPanel({ view }: { view: EngineView }) {
  const blocking = view.issues.filter((i) => i.severity === 'blocking');
  const warnings = view.issues.filter((i) => i.severity !== 'blocking');
  const groupWarnings = view.provenance.groups.flatMap((g) => g.warnings.map((w) => `${g.key}: ${w}`));
  return (
    <div className="space-y-3">
      {blocking.map((i) => <Alert key={i.code + i.message} tone="error" title={humanize(i.code)}>{i.message}</Alert>)}
      {warnings.map((i) => <Alert key={i.code + i.message} tone="warning" title={i.check ? humanize(i.check) : humanize(i.code)}>{i.message}</Alert>)}
      {groupWarnings.map((w) => <Alert key={w} tone="warning">{w}</Alert>)}
      {blocking.length + warnings.length + groupWarnings.length === 0 && <p className="text-sm text-ink-muted">The engine reported no warnings.</p>}
      {view.limitations.length > 0 && (
        <div>
          <h3 className="mb-1 mt-4 text-sm font-semibold text-ink">Known limitations</h3>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-soft">{view.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

export function Disclaimers({ disclaimers, notice }: { disclaimers: Record<string, string> | null; notice?: string }) {
  const entries = Object.entries(disclaimers ?? {});
  return (
    <div className="space-y-2" data-testid="disclaimers">
      {notice && <Alert tone="info" title="Decision-support notice">{notice}</Alert>}
      {entries.map(([k, v]) => (
        <div key={k} className="rounded-lg border border-line bg-surface/60 px-4 py-2.5 text-sm">
          <p className="font-medium text-ink">{DISCLAIMER_TITLES[k] ?? humanize(k)}</p>
          <p className="mt-0.5 text-ink-soft">{v}</p>
        </div>
      ))}
    </div>
  );
}
