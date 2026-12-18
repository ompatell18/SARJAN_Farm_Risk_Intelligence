import { FilePlus2 } from 'lucide-react';
import { useAssessments, useCurrentUser } from '../api/queries';
import type { AssessmentStatus, RiskBand } from '../api/types';
import { AssessmentTable } from '../components/assessment/AssessmentTable';
import { ButtonLink } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Input, Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Pagination } from '../components/ui/Table';
import { canAccess } from '../lib/access';
import { toIso, useUrlFilters } from '../lib/useFilters';

const KEYS = ['parcelId', 'status', 'riskBand', 'modelVersion', 'from', 'to'] as const;

export function AssessmentListPage() {
  const me = useCurrentUser();
  const { values: f, page, set, clear } = useUrlFilters(KEYS);
  const q = useAssessments({
    parcelId: f.parcelId || undefined,
    status: (f.status || undefined) as AssessmentStatus | undefined,
    riskBand: (f.riskBand || undefined) as RiskBand | undefined,
    modelVersion: f.modelVersion || undefined,
    from: toIso(f.from), to: toIso(f.to), page, size: 20,
  });
  return (
    <>
      <PageHeader eyebrow="Assessments" title="Assessment history" description="All stored farm assessments, newest first. Filters are applied by the SARJAN API."
        actions={canAccess(me.data?.roles, 'createAssessment') ? <ButtonLink to="/assessments/new" icon={<FilePlus2 className="size-4" />}>New assessment</ButtonLink> : undefined} />
      <Card>
        <FilterBar onClear={clear}>
          <FilterField label="Parcel ID">{(id) => <Input id={id} value={f.parcelId} onChange={(e) => set({ parcelId: e.target.value })} />}</FilterField>
          <FilterField label="Status">{(id) => (
            <Select id={id} value={f.status} onChange={(e) => set({ status: e.target.value })}>
              <option value="">Any</option><option value="COMPLETED">Completed</option><option value="PARTIALLY_AVAILABLE">Partially available</option><option value="FAILED">Failed</option>
            </Select>)}</FilterField>
          <FilterField label="Risk band">{(id) => (
            <Select id={id} value={f.riskBand} onChange={(e) => set({ riskBand: e.target.value })}>
              <option value="">Any</option><option>Low</option><option>Medium</option><option>High</option>
            </Select>)}</FilterField>
          <FilterField label="Model version">{(id) => <Input id={id} value={f.modelVersion} onChange={(e) => set({ modelVersion: e.target.value })} />}</FilterField>
          <FilterField label="Created from">{(id) => <Input id={id} type="datetime-local" value={f.from} onChange={(e) => set({ from: e.target.value })} />}</FilterField>
          <FilterField label="Created to">{(id) => <Input id={id} type="datetime-local" value={f.to} onChange={(e) => set({ to: e.target.value })} />}</FilterField>
        </FilterBar>
        {q.isPending ? <SkeletonRows rows={8} /> : q.isError ? <div className="p-5"><ErrorState error={q.error} onRetry={() => void q.refetch()} /></div>
          : q.data.items.length === 0 ? <EmptyState title="No assessments match these filters" />
          : <>
              <AssessmentTable items={q.data.items} caption="Assessment history" />
              <Pagination page={q.data.page} totalPages={q.data.totalPages} totalElements={q.data.totalElements} label="assessments" onPage={(p) => set({ page: String(p) })} />
            </>}
      </Card>
    </>
  );
}
