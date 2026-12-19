import { Database, FlaskConical } from 'lucide-react';
import type { EngineView } from '../../lib/engine';
import { groupLabel } from '../../lib/engine';
import { humanize } from '../../lib/format';
import { Badge } from '../ui/Badge';
import { Alert } from '../ui/Feedback';
import { Table, Td, Th } from '../ui/Table';

export function ProvenancePanel({ view }: { view: EngineView }) {
  const p = view.provenance;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {p.overallStatus && <Badge tone={p.overallStatus === 'complete' ? 'brand' : 'medium'}>Data: {humanize(p.overallStatus)}</Badge>}
        {p.usesSyntheticData && <Badge tone="medium" icon={<FlaskConical className="size-3" aria-hidden />}>Synthetic data</Badge>}
        {p.usesRealDeclaredData === false && <Badge tone="outline">No real declared data</Badge>}
        {p.usesUnverifiedSuppliedData && <Badge tone="outline">Includes unverified caller-supplied data</Badge>}
      </div>
      {p.usesSyntheticData && (
        <Alert tone="warning" title="Synthetic demonstration data">
          These indicators come from the Kshetrapal synthetic dataset. They are not satellite, weather-station or survey observations.
        </Alert>
      )}
      {p.groups.length > 0 && (
        <Table caption="Data sources by indicator group">
          <thead><tr><Th>Indicator group</Th><Th>Source</Th><Th>Method</Th><Th>Coverage</Th><Th>Imputed</Th></tr></thead>
          <tbody>
            {p.groups.map((g) => (
              <tr key={g.key}>
                <Td className="font-medium text-ink">{groupLabel(g.key)}</Td>
                <Td>
                  <span className="flex items-center gap-1.5"><Database className="size-3.5 text-ink-muted" aria-hidden />{g.source ?? '—'}</span>
                  <span className="text-xs text-ink-muted">{humanize(g.sourceType)}{g.isSynthetic ? ' · synthetic' : ''}</span>
                </Td>
                <Td>{humanize(g.method)}</Td>
                <Td>{g.coverageSufficient === null ? '—' : g.coverageSufficient ? 'Sufficient' : <span className="text-risk-medium">Insufficient</span>}
                  {g.observationPeriod.length > 0 && <div className="text-xs text-ink-muted">{g.observationPeriod.length} season(s)</div>}</Td>
                <Td>{g.imputed ? <span className="text-risk-medium">Yes{g.imputationMethod ? ` — ${g.imputationMethod}` : ''}</span> : 'No'}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      <MissingAndImputed view={view} />
    </div>
  );
}

export function MissingAndImputed({ view }: { view: EngineView }) {
  const imputed = view.provenance.imputedValues;
  const missing = view.missingFeatures;
  const insufficient = view.provenance.insufficientCoverage;
  if (!imputed.length && !missing.length && !insufficient.length) {
    return <p className="text-sm text-ink-muted">No missing or imputed values were reported.</p>;
  }
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <ListBox title="Missing model inputs" items={missing} empty="None" />
      <ListBox title="Imputed values" items={imputed} empty="None" />
      <ListBox title="Insufficient coverage" items={insufficient} empty="None" />
    </div>
  );
}

function ListBox({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return (
    <div className="rounded-lg border border-line p-3">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">{title} ({items.length})</h4>
      {items.length === 0 ? <p className="mt-1 text-sm text-ink-muted">{empty}</p> : (
        <ul className="mt-1 max-h-48 space-y-0.5 overflow-auto font-mono text-xs text-ink-soft">{items.map((i) => <li key={i}>{i}</li>)}</ul>
      )}
    </div>
  );
}
