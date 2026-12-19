import { ClipboardCheck, FileSearch, Gauge, History, MapPinned, ScrollText, BarChart3 } from 'lucide-react';
import type { ReactNode } from 'react';
import { useAssessments, useAuditEvents, useCurrentUser, useDecisions } from '../api/queries';
import type { AssessmentFilters, AuditFilters, DecisionFilters, Role } from '../api/types';
import { AssessmentTable } from '../components/assessment/AssessmentTable';
import { Badge } from '../components/ui/Badge';
import { ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { PageHeader } from '../components/ui/PageHeader';
import { canAccess, ROLE_LABEL } from '../lib/access';
import { GovtEmblem, TricolourStrip } from '../components/layout/GovtEmblem';

/** A count from a backend total (size=1 query): exact across all stored records, not a page sample. */
function useTotal(kind: 'assessments' | 'decisions' | 'audit', filters: Record<string, string>, enabled = true) {
  const f = { ...filters, size: 1 };
  const a = useAssessments(f as AssessmentFilters, enabled && kind === 'assessments');
  const d = useDecisions(f as unknown as DecisionFilters, enabled && kind === 'decisions');
  const e = useAuditEvents(f as AuditFilters, enabled && kind === 'audit');
  const q = kind === 'assessments' ? a : kind === 'decisions' ? d : e;
  return { value: q.data?.totalElements, loading: q.isPending && enabled, error: q.error };
}

function Stat({ label, value, loading, tone, hint }: { label: string; value: number | undefined; loading: boolean; tone?: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-line bg-panel p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-ink-muted">{label}</div>
      <div className={`mt-1 text-2xl font-semibold tabular-nums ${tone ?? 'text-ink'}`}>
        {loading ? <span className="inline-block h-7 w-12 animate-pulse rounded bg-surface" aria-label="Loading" /> : value === undefined ? '—' : value.toLocaleString('en-IN')}
      </div>
      {hint && <div className="mt-0.5 text-xs text-ink-muted">{hint}</div>}
    </div>
  );
}

function BandDistribution({ low, medium, high }: { low?: number; medium?: number; high?: number }) {
  if (low === undefined || medium === undefined || high === undefined) return null;
  const total = low + medium + high;
  if (total === 0) return <p className="text-sm text-ink-muted">No scored assessments yet.</p>;
  const seg = (n: number) => `${(n / total) * 100}%`;
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full bg-surface" role="img" aria-label={`Low ${low}, Medium ${medium}, High ${high}`}>
        <div className="bg-risk-low" style={{ width: seg(low) }} />
        <div className="bg-[#c9922e]" style={{ width: seg(medium) }} />
        <div className="bg-risk-high" style={{ width: seg(high) }} />
      </div>
      <div className="mt-2 flex flex-wrap gap-4 text-xs text-ink-soft">
        <span>Low {low} ({Math.round((low / total) * 100)}%)</span>
        <span>Medium {medium} ({Math.round((medium / total) * 100)}%)</span>
        <span>High {high} ({Math.round((high / total) * 100)}%)</span>
      </div>
    </div>
  );
}

function QuickActions({ roles }: { roles: Role[] }) {
  const actions: Array<[boolean, string, string, ReactNode]> = [
    [canAccess(roles, 'registerParcel'), 'Register parcel', '/parcels/new-farm', <MapPinned className="size-4" />],
    [roles.includes('LOAN_OFFICER'), 'Record decisions', '/decisions/pending', <ClipboardCheck className="size-4" />],
    [canAccess(roles, 'decisionReview'), 'Review decisions', '/decisions', <FileSearch className="size-4" />],
    [canAccess(roles, 'analysis') && roles.includes('RISK_ANALYST'), 'Indicators & explanations', '/analysis', <BarChart3 className="size-4" />],
    [canAccess(roles, 'audit'), 'Audit events', '/audit', <ScrollText className="size-4" />],
    [canAccess(roles, 'modelInfo'), 'Model information', '/model', <Gauge className="size-4" />],
    [true, 'Assessment history', '/assessments', <History className="size-4" />],
  ];
  return (
    <div className="flex flex-wrap gap-2" data-testid="quick-actions">
      {actions.filter(([ok]) => ok).map(([, label, to, icon], i) => (
        <ButtonLink key={to} to={to} variant={i === 0 ? 'primary' : 'secondary'} icon={icon}>{label}</ButtonLink>
      ))}
    </div>
  );
}

export function DashboardPage() {
  const me = useCurrentUser();
  const roles = me.data?.roles ?? [];
  const isManager = canAccess(roles, 'decisionReview');
  const isAdmin = canAccess(roles, 'audit');
  const isOfficer = roles.includes('LOAN_OFFICER');

  const all = useTotal('assessments', {});
  const completed = useTotal('assessments', { status: 'COMPLETED' });
  const partial = useTotal('assessments', { status: 'PARTIALLY_AVAILABLE' });
  const failed = useTotal('assessments', { status: 'FAILED' });
  const low = useTotal('assessments', { riskBand: 'Low' });
  const medium = useTotal('assessments', { riskBand: 'Medium' });
  const high = useTotal('assessments', { riskBand: 'High' });
  const decisions = useTotal('decisions', {}, isManager);
  const overrides = useTotal('decisions', { override: 'true' }, isManager);
  const audit = useTotal('audit', {}, isAdmin);
  const denied = useTotal('audit', { outcome: 'DENIED' }, isAdmin);
  const awaiting = useTotal('assessments', { status: 'COMPLETED,PARTIALLY_AVAILABLE', hasDecision: 'false' }, isOfficer);
  const recent = useAssessments({ size: 8 });

  const name = me.data?.username ?? 'there';
  return (
    <>
      <div className="mb-5 overflow-hidden rounded-xl border border-line bg-panel">
        <TricolourStrip height={8} />
        <div className="flex items-center justify-between gap-4 px-4 py-3">
          <GovtEmblem size={44} />
          <div className="hidden text-right text-[11px] text-ink-muted sm:block">
            Decision support system · For authorised use only
          </div>
        </div>
      </div>
      <PageHeader
        eyebrow={roles.map((r) => ROLE_LABEL[r]).join(' · ')}
        title={`Welcome, ${name}`}
        description="Explainable farm credit risk estimates for agricultural loan applications. Estimates support, and never replace, an officer's judgement."
      />
      <Card className="mb-6"><CardBody><QuickActions roles={roles} /></CardBody></Card>

      <h2 className="mb-2 text-sm font-semibold text-ink">Assessment summary</h2>
      {all.error ? <ErrorState error={all.error} /> : (
        <div className="mb-2 grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="All assessments" value={all.value} loading={all.loading} />
          <Stat label="Completed (scored)" value={completed.value} loading={completed.loading} tone="text-brand-700" />
          <Stat label="Partial (no score)" value={partial.value} loading={partial.loading} tone="text-risk-medium" />
          <Stat label="Failed (no score)" value={failed.value} loading={failed.loading} tone="text-risk-high" />
        </div>
      )}
      <p className="mb-6 text-xs text-ink-muted">Counts are totals reported by the Kshetrapal API across all stored assessments (synthetic demonstration data). They are not portfolio exposure figures.</p>

      <div className="mb-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader title="Risk-band distribution" subtitle="Completed assessments only" />
          <CardBody><BandDistribution low={low.value} medium={medium.value} high={high.value} /></CardBody>
        </Card>
        {isOfficer && (
          <Card>
            <CardHeader title="Decision queue" subtitle="Completed or partial, no decision recorded" />
            <CardBody>
              <Stat label="Awaiting a decision" value={awaiting.value} loading={awaiting.loading} tone="text-brand-700" />
              <ButtonLink to="/decisions/pending" variant="secondary" size="sm" className="mt-3" icon={<ClipboardCheck className="size-4" />}>Open queue</ButtonLink>
            </CardBody>
          </Card>
        )}
        {isManager && (
          <Card>
            <CardHeader title="Officer decisions" subtitle="Recorded across all assessments" />
            <CardBody className="grid grid-cols-2 gap-3">
              <Stat label="Decisions" value={decisions.value} loading={decisions.loading} />
              <Stat label="Overrides" value={overrides.value} loading={overrides.loading} tone="text-risk-medium" />
            </CardBody>
          </Card>
        )}
        {isAdmin && (
          <Card>
            <CardHeader title="Audit trail" subtitle="All recorded events" />
            <CardBody className="grid grid-cols-2 gap-3">
              <Stat label="Events" value={audit.value} loading={audit.loading} />
              <Stat label="Access denied" value={denied.value} loading={denied.loading} tone="text-risk-high" />
            </CardBody>
          </Card>
        )}
      </div>

      <Card>
        <CardHeader title="Recent assessments" subtitle="The 8 most recent assessments" action={<Badge tone="outline">Newest first</Badge>} />
        {recent.isPending ? <SkeletonRows /> : recent.isError ? <CardBody><ErrorState error={recent.error} onRetry={() => void recent.refetch()} /></CardBody>
          : recent.data.items.length === 0 ? <EmptyState title="No assessments yet">Assessments created by loan officers will appear here.</EmptyState>
          : <AssessmentTable items={recent.data.items} caption="Recent assessments" />}
      </Card>
    </>
  );
}
