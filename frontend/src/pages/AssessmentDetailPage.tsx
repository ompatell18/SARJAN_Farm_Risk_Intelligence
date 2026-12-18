import { ClipboardCheck } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError } from '../api/errors';
import { useAssessment, useCurrentUser, useModelInfo } from '../api/queries';
import type { AssessmentResponse } from '../api/types';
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
import { canAccess } from '../lib/access';
import { readEngineResult, type EngineView } from '../lib/engine';
import { formatDateTime, formatInr, formatNumber, humanize, shortId } from '../lib/format';

const SECTIONS = [
  ['overview', 'Overview'],
  ['risk', 'Risk estimate'],
  ['benchmarks', 'Benchmark comparison'],
  ['findings', 'YES / NO findings'],
  ['red-flags', 'Red flags'],
  ['heatmap', 'Farm health map'],
  ['evidence', 'Evidence quality'],
  ['indicators', 'Indicators'],
  ['explanation', 'Explanation'],
  ['parcel', 'Parcel & loan'],
  ['provenance', 'Data sources'],
  ['warnings', 'Warnings & limitations'],
  ['model', 'Model'],
] as const;

function Section({ id, title, subtitle, children }: { id: string; title: string; subtitle?: string; children: ReactNode }) {
  return (
    <Card className="scroll-mt-24">
      <div id={id} />
      <CardHeader title={title} subtitle={subtitle} />
      <CardBody>{children}</CardBody>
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
  if (q.isPending) return <Spinner label="Loading assessment…" />;
  if (q.isError) {
    return q.error instanceof ApiError && (q.error.isNotFound || q.error.status === 400)
      ? <EmptyState title="Assessment not found">No assessment has the ID “{assessmentId}”.</EmptyState>
      : <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  }
  const a = q.data;
  const view = readEngineResult(a.result);
  const roles = me.data?.roles;
  return (
    <>
      <PageHeader eyebrow="Assessment" title={`Assessment ${shortId(a.assessmentId)}`}
        description={<>Parcel <Link className="font-medium text-brand-700 hover:underline" to={`/parcels/${encodeURIComponent(a.parcelId)}`}>{a.parcelId}</Link> · {formatDateTime(a.createdAt)}</>}
        actions={canAccess(roles, 'recordDecision') && canRecordDecision(a)
          ? <ButtonLink to={`/assessments/${a.assessmentId}/decision`} icon={<ClipboardCheck className="size-4" />}>Record officer decision</ButtonLink> : undefined} />

      <nav aria-label="Assessment sections" className="sticky top-16 z-10 -mx-1 mb-5 flex gap-1 overflow-x-auto border-b border-line bg-surface/95 px-1 py-2 backdrop-blur">
        {SECTIONS.map(([id, label]) => (
          <a key={id} href={`#${id}`} className="whitespace-nowrap rounded-md px-3 py-1.5 text-sm text-ink-soft hover:bg-brand-50 hover:text-brand-700">{label}</a>
        ))}
      </nav>

      <div className="space-y-6">
        <Section id="overview" title="1. Overview">
          <div className="space-y-5">
            <KeyValue columns={3} items={[
              ['Status', <StatusBadge key="s" status={a.status} />],
              ['Risk band', a.status === 'COMPLETED' && a.risk ? <RiskBandBadge key="b" band={a.risk.band} /> : 'No score'],
              ['Synthetic data', a.usesSyntheticData == null ? 'Not reported' : a.usesSyntheticData ? 'Yes' : 'No'],
              ['Assessment ID', <code key="i" className="font-mono text-xs">{a.assessmentId}</code>],
              ['Loan application ID', a.applicationId ? <code key="ap" className="font-mono text-xs">{a.applicationId}</code> : '—'],
              ['Engine assessment version', view.assessmentVersion ?? '—'],
            ]} />
            <div className="border-t border-line pt-4">
              <h3 className="mb-2 text-sm font-semibold text-ink">Officer decision</h3>
              {a.officerDecision ? <DecisionSummary decision={a.officerDecision} />
                : <p className="text-sm text-ink-muted">{a.status === 'FAILED' ? 'Failed assessments cannot carry a decision.' : 'No decision has been recorded yet.'}</p>}
            </div>
            <Disclaimers disclaimers={a.disclaimers} notice={a.notice} />
          </div>
        </Section>

        <Section id="risk" title="2. Risk estimate">
          <RiskEstimate assessment={a} view={view} />
        </Section>

        <Section id="benchmarks" title="3. Agricultural benchmark comparison"
          subtitle="Observed values versus the expected range for the comparison crop and district">
          <BenchmarkComparison ai={view.agriculturalIntelligence} />
        </Section>

        <Section id="findings" title="4. YES / NO indicator findings"
          subtitle="Each benchmark produces one verdict with its reason. Not a loan decision.">
          <BenchmarkFindings ai={view.agriculturalIntelligence} />
        </Section>

        <Section id="red-flags" title="5. Agricultural risk indicators and red flags"
          subtitle="Deficiencies prioritised by severity, with recommended follow-up">
          <RedFlagsPanel ai={view.agriculturalIntelligence} />
        </Section>

        <Section id="heatmap" title="6. Interactive farm health map"
          subtitle="Parcel-level colouring per indicator. NDVI is observed per parcel per season, not per pixel.">
          <FarmHealthMap view={view} />
        </Section>

        <Section id="evidence" title="7. Evidence quality and reliability"
          subtitle="How reliable the agricultural evidence is. Separate from model accuracy or risk probability.">
          <EvidenceQualityPanel ai={view.agriculturalIntelligence} />
        </Section>

        <Section id="indicators" title="8. Agricultural indicators (raw engine output)">
          <IndicatorsPanel groups={view.indicators} missingFeatures={view.missingFeatures} />
        </Section>

        <Section id="explanation" title="9. Explanation and reason codes" subtitle="SHAP contributions to the model's log-odds">
          <ExplanationPanel explainability={a.status === 'COMPLETED' ? view.explainability : null} />
        </Section>

        <Section id="parcel" title="10. Parcel and loan terms" subtitle="As assessed by the engine">
          <ParcelAndLoan view={view} />
        </Section>

        <Section id="provenance" title="11. Data sources and provenance">
          <ProvenancePanel view={view} />
        </Section>

        <Section id="warnings" title="12. Warnings and limitations">
          <WarningsPanel view={view} />
        </Section>

        <Section id="model" title="13. Model information">
          <ModelSection view={view} canSeeModelInfo={canAccess(roles, 'modelInfo')} />
        </Section>
      </div>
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
