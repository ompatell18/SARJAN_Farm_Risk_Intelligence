import { ArrowDownRight, ArrowUpRight, ChevronDown, ClipboardCheck } from 'lucide-react';
import { useMemo, useState, type ReactNode } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError } from '../api/errors';
import { useAssessment, useCurrentUser, useModelInfo } from '../api/queries';
import type { AssessmentResponse } from '../api/types';
import { AiBrief } from '../components/assessment/AiBrief';
import { FarmerLetter } from '../components/assessment/FarmerLetter';
import { ReportLinks } from '../components/assessment/ReportLinks';
import { BenchmarkComparison, BenchmarkFindings, EvidenceQualityPanel, RedFlagsPanel } from '../components/assessment/AgriculturalIntelligence';
import { FarmHealthMap } from '../components/assessment/FarmHealthMap';
import { RiskBandBadge, StatusBadge } from '../components/assessment/Badges';
import { DecisionSummary } from '../components/assessment/DecisionSummary';
import { ExplanationPanel } from '../components/assessment/Explanation';
import { IndicatorsPanel } from '../components/assessment/Indicators';
import { ModelInfoPanel } from '../components/assessment/ModelInfoPanel';
import { ProvenancePanel } from '../components/assessment/Provenance';
import { RiskEstimate } from '../components/assessment/RiskEstimate';
import { Disclaimers, WarningsPanel } from '../components/assessment/Warnings';
import { Badge } from '../components/ui/Badge';
import { ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { EmptyState, ErrorState, Spinner } from '../components/ui/Feedback';
import { KeyValue, PageHeader } from '../components/ui/PageHeader';
import { cx } from '../components/ui/cx';
import { canAccess } from '../lib/access';
import { readEngineResult, type EngineView } from '../lib/engine';
import { formatDateTime, formatInr, formatNumber, humanize, shortId } from '../lib/format';

type DetailTab = 'summary' | 'evidence' | 'technical';

const TABS: ReadonlyArray<{ id: DetailTab; label: string }> = [
  { id: 'summary', label: 'Summary' },
  { id: 'evidence', label: 'Evidence' },
  { id: 'technical', label: 'Technical' },
];

function Section({
  id,
  title,
  subtitle,
  collapsible = false,
  defaultOpen = false,
  children,
}: {
  id: string;
  title: string;
  subtitle?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(!collapsible || defaultOpen);
  const bodyId = `${id}-content`;

  if (!collapsible) {
    return (
      <Card className="scroll-mt-24">
        <div id={id} />
        <CardHeader title={title} subtitle={subtitle} />
        <CardBody>{children}</CardBody>
      </Card>
    );
  }

  return (
    <Card className="scroll-mt-24">
      <div id={id} />
      <button
        type="button"
        aria-expanded={open}
        aria-controls={bodyId}
        onClick={() => setOpen((prev) => !prev)}
        className={cx(
          'flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-surface/60',
          open ? 'rounded-t-xl border-b border-line' : 'rounded-xl',
        )}
      >
        <div>
          <h2 className="text-[15px] font-semibold text-ink">{title}</h2>
          {subtitle && <p className="mt-0.5 text-sm text-ink-muted">{subtitle}</p>}
        </div>
        <ChevronDown
          className={cx('size-4 shrink-0 text-ink-muted transition-transform duration-200', open && 'rotate-180')}
          aria-hidden
        />
      </button>
      {open && (
        <div id={bodyId}>
          <CardBody>{children}</CardBody>
        </div>
      )}
    </Card>
  );
}

export function canRecordDecision(a: AssessmentResponse): boolean {
  return !a.officerDecision && a.status !== 'FAILED' && !!a.applicationId;
}

export function AssessmentDetailPage() {
  const { assessmentId = '' } = useParams();
  const q = useAssessment(assessmentId);
  const me = useCurrentUser();
  const [tab, setTab] = useState<DetailTab>('summary');

  const topFactors = useMemo(() => {
    if (!q.data || q.data.status !== 'COMPLETED') return [];
    const ex = readEngineResult(q.data.result).explainability;
    if (!ex) return [];
    return [...ex.increasing, ...ex.protective]
      .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
      .slice(0, 3);
  }, [q.data]);

  if (q.isPending) return <Spinner label="Loading assessment…" />;
  if (q.isError) {
    return q.error instanceof ApiError && (q.error.isNotFound || q.error.status === 400)
      ? <EmptyState title="Assessment not found">No assessment has the ID “{assessmentId}”.</EmptyState>
      : <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  }
  const a = q.data;
  const view = readEngineResult(a.result);
  const roles = me.data?.roles;
  const showDecisionBar = canAccess(roles, 'recordDecision') && canRecordDecision(a);

  return (
    <>
      <PageHeader
        eyebrow="Assessment"
        title={`Assessment ${shortId(a.assessmentId)}`}
        description={<>Parcel <Link className="font-medium text-brand-700 hover:underline" to={`/parcels/${encodeURIComponent(a.parcelId)}`}>{a.parcelId}</Link> · {formatDateTime(a.createdAt)}</>}
      />

      <div
        role="tablist"
        aria-label="Assessment sections"
        className="sticky top-16 z-10 mb-6 grid grid-cols-3 gap-1 rounded-xl border border-line-strong bg-panel/95 p-1 shadow-sm backdrop-blur"
      >
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            onClick={() => setTab(t.id)}
            className={cx(
              'rounded-lg px-3 py-2 text-sm font-medium transition-colors',
              tab === t.id ? 'bg-brand-700 text-white shadow-sm' : 'text-ink-soft hover:bg-surface hover:text-ink',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'summary' && (
        <div role="tabpanel" id="panel-summary" aria-labelledby="tab-summary" className="space-y-6">
          <AiBrief assessment={a} />
          <ReportLinks assessment={a} />

          <Section id="overview" title="Overview">
            <div className="space-y-5">
              <KeyValue columns={3} items={[
                ['Status', <StatusBadge key="s" status={a.status} />],
                ['Risk band', a.status === 'COMPLETED' && a.risk ? <RiskBandBadge key="b" band={a.risk.band} /> : 'No score'],
                ['Synthetic data', a.usesSyntheticData == null ? 'Not reported' : a.usesSyntheticData ? 'Yes' : 'No'],
                ['Assessment ID', <code key="i" className="font-mono text-xs">{a.assessmentId}</code>],
                ['Loan application ID', a.applicationId ? <code key="ap" className="font-mono text-xs">{a.applicationId}</code> : '—'],
                ['Engine assessment version', view.assessmentVersion ?? '—'],
              ]} />
              <Disclaimers disclaimers={a.disclaimers} notice={a.notice} />
            </div>
          </Section>

          <Section id="risk" title="Risk estimate">
            <RiskEstimate assessment={a} view={view} />
          </Section>

          <Section id="top-factors" title="Top SHAP factors" subtitle="Strongest drivers behind the risk estimate. See Technical for full breakdown.">
            {topFactors.length > 0 ? (
              <ul className="divide-y divide-line rounded-lg border border-line bg-surface/40">
                {topFactors.map((c) => {
                  const up = c.direction === 'increases_risk';
                  return (
                    <li key={c.feature} className="flex items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-medium text-ink">{c.displayName}</div>
                        <div className="text-xs text-ink-muted">Value: {formatNumber(c.value)}</div>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className={cx('inline-flex items-center gap-1 text-xs font-medium', up ? 'text-risk-high' : 'text-risk-low')}>
                          {up ? <ArrowUpRight className="size-3.5" aria-hidden /> : <ArrowDownRight className="size-3.5" aria-hidden />}
                          {up ? 'Increases risk' : 'Reduces risk'}
                        </span>
                        <code className="rounded bg-panel px-2 py-0.5 font-mono text-xs tabular-nums text-ink-soft ring-1 ring-line">
                          {c.contribution > 0 ? '+' : ''}{c.contribution.toFixed(3)}
                        </code>
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="text-sm text-ink-muted">No SHAP explanation available for this assessment.</p>
            )}
          </Section>

          <Section id="decision" title="Officer decision">
            {a.officerDecision ? (
              <DecisionSummary decision={a.officerDecision} />
            ) : (
              <p className="text-sm text-ink-muted">
                {a.status === 'FAILED' ? 'Failed assessments cannot carry a decision.' : 'No decision has been recorded yet.'}
              </p>
            )}
          </Section>

          <FarmerLetter assessment={a} />
        </div>
      )}

      {tab === 'evidence' && (
        <div role="tabpanel" id="panel-evidence" aria-labelledby="tab-evidence" className="space-y-6">
          <Section id="red-flags" title="Agricultural risk indicators and red flags"
            subtitle="Deficiencies prioritised by severity, with recommended follow-up" collapsible>
            <RedFlagsPanel ai={view.agriculturalIntelligence} />
          </Section>

          <Section id="heatmap" title="Interactive farm health map"
            subtitle="Parcel-level colouring per indicator. NDVI is observed per parcel per season, not per pixel." collapsible>
            <FarmHealthMap view={view} parcelId={a.parcelId} />
          </Section>

          <Section id="benchmarks" title="Agricultural benchmark comparison"
            subtitle="Observed values versus the expected range for the comparison crop and district" collapsible>
            <BenchmarkComparison ai={view.agriculturalIntelligence} />
          </Section>

          <Section id="findings" title="YES / NO indicator findings"
            subtitle="Each benchmark produces one verdict with its reason. Not a loan decision." collapsible>
            <BenchmarkFindings ai={view.agriculturalIntelligence} />
          </Section>

          <Section id="evidence" title="Evidence quality and reliability"
            subtitle="How reliable the agricultural evidence is. Separate from model accuracy or risk probability." collapsible>
            <EvidenceQualityPanel ai={view.agriculturalIntelligence} />
          </Section>

          <Section id="indicators" title="Agricultural indicators (raw engine output)" collapsible>
            <IndicatorsPanel groups={view.indicators} missingFeatures={view.missingFeatures} />
          </Section>
        </div>
      )}

      {tab === 'technical' && (
        <div role="tabpanel" id="panel-technical" aria-labelledby="tab-technical" className="space-y-6">
          <Section id="explanation" title="Explanation and reason codes" subtitle="SHAP contributions to the model's log-odds" collapsible>
            <ExplanationPanel explainability={a.status === 'COMPLETED' ? view.explainability : null} />
          </Section>

          <Section id="model" title="Model information" collapsible>
            <ModelSection view={view} canSeeModelInfo={canAccess(roles, 'modelInfo')} />
          </Section>

          <Section id="provenance" title="Data sources and provenance" collapsible>
            <ProvenancePanel view={view} />
          </Section>

          <Section id="parcel" title="Parcel and loan terms" subtitle="As assessed by the engine" collapsible>
            <ParcelAndLoan view={view} />
          </Section>

          <Section id="warnings" title="Warnings and limitations" collapsible>
            <WarningsPanel view={view} />
          </Section>
        </div>
      )}

      {showDecisionBar && (
        <div
          role="region"
          aria-label="Decision action bar"
          className="sticky bottom-0 z-20 -mx-4 mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line bg-panel/95 px-4 py-3 shadow-lg backdrop-blur sm:-mx-6 sm:px-6"
        >
          <div className="flex items-center gap-2 text-sm text-ink-soft">
            <span>Assessment ready for officer review</span>
            {a.status === 'COMPLETED' && a.risk && <RiskBandBadge band={a.risk.band} />}
          </div>
          <ButtonLink to={`/assessments/${a.assessmentId}/decision`} icon={<ClipboardCheck className="size-4" />}>
            Record officer decision
          </ButtonLink>
        </div>
      )}
    </>
  );
}

function ParcelAndLoan({ view }: { view: EngineView }) {
  const p = view.parcel ?? {};
  const l = view.loanTerms ?? {};
  const n = (v: unknown, unit = '') => (v === null || v === undefined ? 'Not available' : `${formatNumber(v, 4)}${unit}`);
  const warnings = Array.isArray(p.geometry_warnings) ? (p.geometry_warnings as unknown[]).map(String) : [];
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div>
        <h3 className="mb-2 text-sm font-semibold text-ink">Parcel</h3>
        {view.parcel ? (
          <KeyValue items={[
            ['Farm area used', n(p.farm_area_ha, ' ha')],
            ['Area basis', humanize(p.farm_area_basis)],
            ['Geodesic area', n(p.geodesic_area_ha, ' ha')],
            ['Recorded area', n(p.recorded_area_ha, ' ha')],
            ['Geodesic vs recorded', p.geodesic_vs_recorded_pct == null ? 'Not available' : `${formatNumber(p.geodesic_vs_recorded_pct, 2)}%`],
            ['Soil type', p.soil_type ? humanize(String(p.soil_type)) : 'Not available'],
            ['Geometry valid', p.geometry_valid == null ? 'Not reported' : p.geometry_valid ? 'Yes' : 'No'],
            ['Boundary source', humanize(p.boundary_source)],
          ]} />
        ) : <p className="text-sm text-ink-muted">The engine did not return parcel details.</p>}
        {warnings.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm text-risk-medium">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold text-ink">Loan terms</h3>
        {view.loanTerms ? (
          <KeyValue items={[
            ['Loan amount', typeof l.loan_amount_inr === 'number' ? formatInr(l.loan_amount_inr) : 'Not available'],
            ['Loan per hectare', typeof l.loan_amount_per_ha === 'number' ? formatInr(l.loan_amount_per_ha) : 'Not available'],
            ['Loan / scale of finance', n(l.loan_to_sof_ratio)],
            ['Scale of finance', typeof l.scale_of_finance_inr_ha === 'number' ? `${formatInr(l.scale_of_finance_inr_ha)} per ha` : 'Not available'],
            ['Financed crop', l.financed_crop ? humanize(String(l.financed_crop)) : 'Not specified'],
            ['Financed season', (l.financed_season as string) ?? '—'],
            ['Loan / SoF basis', typeof l.loan_to_sof_ratio_basis === 'string' ? l.loan_to_sof_ratio_basis : '—'],
            ['Provenance', provenanceText(l.provenance)],
          ]} />
        ) : <p className="text-sm text-ink-muted">The engine did not return loan terms.</p>}
      </div>
    </div>
  );
}

function provenanceText(v: unknown): string {
  if (typeof v === 'string') return humanize(v);
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>;
    return [typeof o.note === 'string' ? o.note : null, typeof o.source_type === 'string' ? `(${humanize(o.source_type)})` : null].filter(Boolean).join(' ') || '—';
  }
  return '—';
}

function ModelSection({ view, canSeeModelInfo }: { view: EngineView; canSeeModelInfo: boolean }) {
  const info = useModelInfo(canSeeModelInfo);
  const p = view.prediction;
  return (
    <div className="space-y-5">
      {p ? (
        <KeyValue columns={3} items={[
          ['Model used', p.modelName ?? '—'],
          ['Version', p.modelVersion ? <code key="v" className="font-mono text-xs">{p.modelVersion}</code> : '—'],
          ['Type', p.modelType ?? '—'],
          ['Prediction point', p.predictionPoint ?? '—'],
          ['Target', p.targetDefinition ?? '—'],
          ['Model input status', view.modelInputStatus ? humanize(view.modelInputStatus) : '—'],
        ]} />
      ) : (
        <p className="text-sm text-ink-muted">The model was not run for this assessment{view.modelInputStatus ? ` (model input status: ${humanize(view.modelInputStatus)})` : ''}.</p>
      )}
      {canSeeModelInfo && (
        <div className="border-t border-line pt-4">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-ink">Current model <Badge tone="outline">from GET /model-info</Badge></h3>
          {info.isPending ? <Spinner /> : info.isError ? <ErrorState error={info.error} onRetry={() => void info.refetch()} /> : <ModelInfoPanel info={info.data} compact />}
        </div>
      )}
    </div>
  );
}
