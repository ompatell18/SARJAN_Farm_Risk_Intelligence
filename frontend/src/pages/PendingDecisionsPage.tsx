import { useAssessments } from '../api/queries';
import type { AssessmentFilters } from '../api/types';
import { AssessmentTable } from '../components/assessment/AssessmentTable';
import { Card, CardBody } from '../components/ui/Card';
import { Alert, EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Pagination } from '../components/ui/Table';
import { useUrlFilters } from '../lib/useFilters';

const DECIDABLE: AssessmentFilters['status'] = 'COMPLETED,PARTIALLY_AVAILABLE';

/**
 * Assessments awaiting an officer decision: completed or partially available assessments with no decision recorded.
 * The API filters on both (`hasDecision=false`, several statuses), so counts and pages are exact. Failed assessments
 * cannot carry a decision and are never listed here.
 */
export function PendingDecisionsPage() {
  const { values: f, page, set, clear } = useUrlFilters(['status'] as const);
  const status = (f.status === 'COMPLETED' || f.status === 'PARTIALLY_AVAILABLE' ? f.status : DECIDABLE);
  const q = useAssessments({ status, hasDecision: false, page, size: 20 });
  return (
    <>
      <PageHeader eyebrow="Decisions" title="Record officer decisions" description="Assessments without a recorded decision. Open one to review it and record your decision." />
      <Card>
        <FilterBar onClear={clear}>
          <FilterField label="Status">{(id) => (
            <Select id={id} value={f.status} onChange={(e) => set({ status: e.target.value })}>
              <option value="">Completed or partial</option><option value="COMPLETED">Completed</option><option value="PARTIALLY_AVAILABLE">Partially available</option>
            </Select>)}</FilterField>
        </FilterBar>
        {q.isPending ? <SkeletonRows /> : q.isError ? <CardBody><ErrorState error={q.error} onRetry={() => void q.refetch()} /></CardBody> : (
          <>
            <CardBody><Alert tone="info">{q.data.totalElements} {q.data.totalElements === 1 ? 'assessment awaits' : 'assessments await'} an officer decision.</Alert></CardBody>
            {q.data.items.length === 0 ? <EmptyState title="Nothing awaiting a decision" /> : <AssessmentTable items={q.data.items} caption="Assessments awaiting a decision" />}
            <Pagination page={q.data.page} totalPages={q.data.totalPages} totalElements={q.data.totalElements} label="awaiting a decision" onPage={(p) => set({ page: String(p) })} />
          </>
        )}
      </Card>
    </>
  );
}
