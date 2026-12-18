import { Link } from 'react-router';
import { useDecisions } from '../api/queries';
import { DECISION_TYPES, type DecisionType } from '../api/types';
import { DecisionBadge, VerifiedBadge } from '../components/assessment/Badges';
import { Card } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Input, Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Pagination, Table, Td, Th } from '../components/ui/Table';
import { formatDateTime, humanize, shortId } from '../lib/format';
import { toIso, useUrlFilters } from '../lib/useFilters';

export function DecisionReviewPage() {
  const { values: f, page, set, clear } = useUrlFilters(['officerId', 'decision', 'override', 'from', 'to'] as const);
  const q = useDecisions({
    officerId: f.officerId || undefined,
    decision: (f.decision || undefined) as DecisionType | undefined,
    override: f.override === '' ? undefined : f.override === 'true',
    from: toIso(f.from), to: toIso(f.to), page, size: 20,
  });
  return (
    <>
      <PageHeader eyebrow="Credit management" title="Decision review" description="Officer decisions recorded against risk estimates, newest first. Overrides are decisions that go against the estimate." />
      <Card>
        <FilterBar onClear={clear}>
          <FilterField label="Decision">{(id) => (
            <Select id={id} value={f.decision} onChange={(e) => set({ decision: e.target.value })}>
              <option value="">Any</option>{DECISION_TYPES.map((d) => <option key={d} value={d}>{humanize(d)}</option>)}
            </Select>)}</FilterField>
          <FilterField label="Override">{(id) => (
            <Select id={id} value={f.override} onChange={(e) => set({ override: e.target.value })}>
              <option value="">Any</option><option value="true">Overrides only</option><option value="false">Non-overrides</option>
            </Select>)}</FilterField>
          <FilterField label="Officer ID (subject)">{(id) => <Input id={id} value={f.officerId} onChange={(e) => set({ officerId: e.target.value })} />}</FilterField>
          <FilterField label="Decided from">{(id) => <Input id={id} type="datetime-local" value={f.from} onChange={(e) => set({ from: e.target.value })} />}</FilterField>
          <FilterField label="Decided to">{(id) => <Input id={id} type="datetime-local" value={f.to} onChange={(e) => set({ to: e.target.value })} />}</FilterField>
        </FilterBar>
        {q.isPending ? <SkeletonRows rows={6} /> : q.isError ? <div className="p-5"><ErrorState error={q.error} onRetry={() => void q.refetch()} /></div>
          : q.data.items.length === 0 ? <EmptyState title="No decisions match these filters" />
          : <>
              <Table caption="Officer decisions">
                <thead><tr><Th>Decided</Th><Th>Decision</Th><Th>Officer</Th><Th>Assessment</Th><Th>Comments</Th><Th>Override reason</Th></tr></thead>
                <tbody>
                  {q.data.items.map((d) => (
                    <tr key={d.decisionId}>
                      <Td className="whitespace-nowrap text-xs">{formatDateTime(d.decidedAt)}</Td>
                      <Td><DecisionBadge decision={d.decision} override={d.override} /></Td>
                      <Td>
                        <div className="text-ink">{d.officerUsername ?? <code className="font-mono text-xs">{d.officerId}</code>}</div>
                        <VerifiedBadge verified={d.officerVerified} />
                      </Td>
                      <Td><Link className="font-mono text-xs text-brand-700 hover:underline" to={`/assessments/${d.assessmentId}`}>{shortId(d.assessmentId)}</Link></Td>
                      <Td className="max-w-xs"><p className="line-clamp-2" title={d.comments}>{d.comments}</p></Td>
                      <Td className="max-w-xs"><p className="line-clamp-2" title={d.overrideReason ?? ''}>{d.overrideReason ?? '—'}</p></Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pagination page={q.data.page} totalPages={q.data.totalPages} totalElements={q.data.totalElements} label="decisions" onPage={(p) => set({ page: String(p) })} />
            </>}
      </Card>
    </>
  );
}
