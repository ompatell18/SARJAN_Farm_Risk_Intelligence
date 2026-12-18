import { GitCompare, X } from 'lucide-react';
import { Link, useSearchParams } from 'react-router';
import { useAssessment, useAssessments } from '../api/queries';
import type { AssessmentResponse, RiskBand } from '../api/types';
import { RiskBandBadge, StatusBadge } from '../components/assessment/Badges';
import { ExplanationPanel } from '../components/assessment/Explanation';
import { IndicatorsPanel } from '../components/assessment/Indicators';
import { RiskEstimate } from '../components/assessment/RiskEstimate';
import { Button } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { Alert, EmptyState, ErrorState, SkeletonRows, Spinner } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Pagination, Table, Td, Th } from '../components/ui/Table';
import { featureLabel, readEngineResult } from '../lib/engine';
import { formatDateTime, formatNumber, formatPercent, shortId } from '../lib/format';

/** Risk-analyst workspace: indicators and SHAP explanations of one assessment, or two side by side. */
export function AnalysisPage() {
  const [params, setParams] = useSearchParams();
  const a = params.get('a') ?? '';
  const b = params.get('b') ?? '';
  const band = params.get('band') ?? '';
  const page = Number(params.get('page') ?? '0') || 0;
  const list = useAssessments({ status: 'COMPLETED', riskBand: (band || undefined) as RiskBand | undefined, page, size: 10 });
  const update = (next: Record<string, string>) => {
    const p = new URLSearchParams(params);
    Object.entries(next).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    setParams(p, { replace: true });
  };

  return (
    <>
      <PageHeader eyebrow="Risk analysis" title="Indicators and explanations"
        description="Inspect the agricultural indicators and SHAP explanations behind completed assessments, and compare two assessments where both have scores." />
      <Card className="mb-6">
        <CardHeader title="Completed assessments" subtitle="Choose one to analyse, and optionally a second to compare" />
        <FilterBar onClear={() => update({ band: '', page: '' })}>
          <FilterField label="Risk band">{(id) => (
            <Select id={id} value={band} onChange={(e) => update({ band: e.target.value, page: '' })}>
              <option value="">Any</option><option>Low</option><option>Medium</option><option>High</option>
            </Select>)}</FilterField>
        </FilterBar>
        {list.isPending ? <SkeletonRows /> : list.isError ? <CardBody><ErrorState error={list.error} /></CardBody>
          : list.data.items.length === 0 ? <EmptyState title="No completed assessments" />
          : <>
              <Table caption="Completed assessments">
                <thead><tr><Th>Assessment</Th><Th>Parcel</Th><Th>Band</Th><Th className="text-right">Score</Th><Th>Created</Th><Th /></tr></thead>
                <tbody>
                  {list.data.items.map((s) => (
                    <tr key={s.assessmentId} className={s.assessmentId === a || s.assessmentId === b ? 'bg-brand-50/60' : undefined}>
                      <Td><code className="font-mono text-xs">{shortId(s.assessmentId)}</code></Td>
                      <Td>{s.parcelId}</Td>
                      <Td><RiskBandBadge band={s.risk?.band} /></Td>
                      <Td className="text-right tabular-nums">{s.risk?.score ?? '—'}</Td>
                      <Td className="text-xs">{formatDateTime(s.createdAt)}</Td>
                      <Td className="whitespace-nowrap text-right">
                        <Button size="sm" variant={s.assessmentId === a ? 'primary' : 'secondary'} onClick={() => update({ a: s.assessmentId, b: b === s.assessmentId ? '' : b })}>Analyse</Button>{' '}
                        <Button size="sm" variant="ghost" disabled={!a || s.assessmentId === a} icon={<GitCompare className="size-3.5" />} onClick={() => update({ b: s.assessmentId })}>Compare</Button>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pagination page={list.data.page} totalPages={list.data.totalPages} totalElements={list.data.totalElements} label="completed assessments" onPage={(p) => update({ page: String(p) })} />
            </>}
      </Card>
      {!a && <Alert tone="info">Select an assessment above. Partial and failed assessments have no score or explanation, so they are not listed here.</Alert>}
      {a && b && <Comparison a={a} b={b} onClose={() => update({ b: '' })} />}
      {a && !b && <SingleAnalysis id={a} />}
    </>
  );
}

function SingleAnalysis({ id }: { id: string }) {
  const q = useAssessment(id);
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} />;
  const view = readEngineResult(q.data.result);
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title={`Assessment ${shortId(id)} · ${q.data.parcelId}`} action={<Link className="text-sm font-medium text-brand-700 hover:underline" to={`/assessments/${id}`}>Full details</Link>} />
        <CardBody><RiskEstimate assessment={q.data} view={view} /></CardBody>
      </Card>
      <Card><CardHeader title="SHAP explanation" /><CardBody><ExplanationPanel explainability={q.data.status === 'COMPLETED' ? view.explainability : null} /></CardBody></Card>
      <Card><CardHeader title="Agricultural indicators" /><CardBody><IndicatorsPanel groups={view.indicators} missingFeatures={view.missingFeatures} /></CardBody></Card>
    </div>
  );
}

function Comparison({ a, b, onClose }: { a: string; b: string; onClose: () => void }) {
  const qa = useAssessment(a);
  const qb = useAssessment(b);
  if (qa.isPending || qb.isPending) return <Spinner />;
  if (qa.isError || qb.isError) return <ErrorState error={qa.error ?? qb.error} />;
  return <ComparisonTable left={qa.data} right={qb.data} onClose={onClose} />;
}

export function ComparisonTable({ left, right, onClose }: { left: AssessmentResponse; right: AssessmentResponse; onClose?: () => void }) {
  const lv = readEngineResult(left.result);
  const rv = readEngineResult(right.result);
  const scored = left.status === 'COMPLETED' && right.status === 'COMPLETED' && left.risk && right.risk;
  const shapL = new Map(lv.explainability?.shapValues.map((s) => [s.feature, s.value]) ?? []);
  const shapR = new Map(rv.explainability?.shapValues.map((s) => [s.feature, s.value]) ?? []);
  const featL = lv.features ?? {};
  const featR = rv.features ?? {};
  const top = [...new Set([...(lv.explainability?.increasing ?? []), ...(lv.explainability?.protective ?? []),
    ...(rv.explainability?.increasing ?? []), ...(rv.explainability?.protective ?? [])].map((c) => c.feature))];
  const shap = (v: number | undefined) => (v === undefined ? <span className="text-ink-muted">—</span>
    : <span className={v > 0 ? 'text-risk-high' : v < 0 ? 'text-risk-low' : ''}>{v > 0 ? '+' : ''}{v.toFixed(3)}</span>);
  return (
    <Card>
      <CardHeader title="Comparison" subtitle="Values exactly as returned for each assessment; positive SHAP increases risk, negative reduces it"
        action={onClose && <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={onClose}>Close comparison</Button>} />
      {!scored && <CardBody><Alert tone="warning">Both assessments need a risk score to be compared.</Alert></CardBody>}
      <Table caption="Assessment comparison">
        <thead><tr><Th>Measure</Th><Th>{shortId(left.assessmentId)} · {left.parcelId}</Th><Th>{shortId(right.assessmentId)} · {right.parcelId}</Th></tr></thead>
        <tbody>
          <tr><Td>Status</Td><Td><StatusBadge status={left.status} /></Td><Td><StatusBadge status={right.status} /></Td></tr>
          <tr><Td>Risk band</Td><Td><RiskBandBadge band={left.risk?.band} /></Td><Td><RiskBandBadge band={right.risk?.band} /></Td></tr>
          <tr><Td>Score</Td><Td className="tabular-nums">{left.risk?.score ?? '—'}</Td><Td className="tabular-nums">{right.risk?.score ?? '—'}</Td></tr>
          <tr><Td>Probability</Td><Td>{formatPercent(left.risk?.probability)}</Td><Td>{formatPercent(right.risk?.probability)}</Td></tr>
          <tr><Td>Model version</Td><Td className="font-mono text-xs">{left.risk?.modelVersion ?? '—'}</Td><Td className="font-mono text-xs">{right.risk?.modelVersion ?? '—'}</Td></tr>
          {scored && top.map((f) => (
            <tr key={f}>
              <Td className="text-ink">{featureLabel(f)}</Td>
              <Td><span className="tabular-nums">{formatNumber(featL[f])}</span> <span className="ml-2 font-mono text-xs">{shap(shapL.get(f))}</span></Td>
              <Td><span className="tabular-nums">{formatNumber(featR[f])}</span> <span className="ml-2 font-mono text-xs">{shap(shapR.get(f))}</span></Td>
            </tr>
          ))}
        </tbody>
      </Table>
      {scored && left.risk!.modelVersion !== right.risk!.modelVersion && (
        <CardBody><Alert tone="warning">The two assessments used different model versions, so their contributions are not directly comparable.</Alert></CardBody>
      )}
    </Card>
  );
}
