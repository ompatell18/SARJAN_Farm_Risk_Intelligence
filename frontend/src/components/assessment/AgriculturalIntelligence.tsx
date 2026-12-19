/**
 * Agricultural intelligence sections for the assessment result page:
 *
 *   * `<BenchmarkComparison />`  - observed vs expected per indicator, with deviation bars and a status chip.
 *   * `<BenchmarkFindings />`   - YES / NO / INSUFFICIENT EVIDENCE list, each with a plain-language reason.
 *   * `<EvidenceQualityPanel />` - evidence-quality score, classification and factor breakdown.
 *   * `<RedFlagsPanel />`        - prioritised list of moderate / high / critical deficiencies.
 *
 * Every value is read from the engine `EngineView.agriculturalIntelligence`. If the backend omits the block
 * these components render an "unavailable" notice rather than an invented default.
 *
 * None of these YES/NO verdicts is a loan decision; the disclaimer carried by every benchmark payload is
 * echoed in `<BenchmarkFindings />`.
 */
import { AlertTriangle, CheckCircle2, CircleHelp, FlaskConical, Info, ShieldAlert, Sparkles } from 'lucide-react';
import type { ReactNode } from 'react';
import type {
  AgriculturalIntelligence as AIBlock,
  BenchmarkFinding,
  BenchmarkRow,
  EvidenceClass,
  EvidenceQuality,
  RedFlag,
  Severity,
} from '../../lib/engine';
import { Badge } from '../ui/Badge';

// ── shared visual tokens ─────────────────────────────────────────────────────

const SEVERITY_TONE: Record<Severity, { label: string; classes: string; dot: string }> = {
  critical: { label: 'Critical', classes: 'bg-risk-high-bg text-risk-high', dot: 'bg-risk-high' },
  high: { label: 'High', classes: 'bg-risk-high-bg text-risk-high', dot: 'bg-risk-high' },
  moderate: { label: 'Moderate', classes: 'bg-risk-medium-bg text-risk-medium', dot: 'bg-risk-medium' },
  low: { label: 'Low', classes: 'bg-brand-50 text-brand-700', dot: 'bg-brand-500' },
  informational: { label: 'Informational', classes: 'bg-surface text-ink-soft', dot: 'bg-ink-muted' },
};

const STATUS_TONE: Record<BenchmarkRow['status'], { label: string; classes: string }> = {
  MEETS: { label: 'Meets benchmark', classes: 'bg-brand-50 text-brand-700' },
  ABOVE: { label: 'Above benchmark', classes: 'bg-risk-medium-bg text-risk-medium' },
  BELOW: { label: 'Below benchmark', classes: 'bg-risk-high-bg text-risk-high' },
  REQUIRES_ATTENTION: { label: 'Requires attention', classes: 'bg-risk-medium-bg text-risk-medium' },
  INSUFFICIENT_DATA: { label: 'Insufficient data', classes: 'bg-surface text-ink-soft' },
};

const FINDING_TONE: Record<BenchmarkFinding['finding'], { label: string; icon: ReactNode; classes: string }> = {
  YES: { label: 'YES — meets the defined benchmark', icon: <CheckCircle2 className="size-4" aria-hidden />,
    classes: 'bg-brand-50 text-brand-700' },
  NO: { label: 'NO — does not meet the benchmark', icon: <AlertTriangle className="size-4" aria-hidden />,
    classes: 'bg-risk-high-bg text-risk-high' },
  INSUFFICIENT_EVIDENCE: { label: 'INSUFFICIENT EVIDENCE', icon: <CircleHelp className="size-4" aria-hidden />,
    classes: 'bg-surface text-ink-soft' },
};

const EVIDENCE_TONE: Record<EvidenceClass, { label: string; classes: string }> = {
  HIGH: { label: 'High evidence quality', classes: 'bg-brand-50 text-brand-700' },
  MODERATE: { label: 'Moderate evidence quality', classes: 'bg-risk-medium-bg text-risk-medium' },
  LOW: { label: 'Low evidence quality', classes: 'bg-risk-medium-bg text-risk-medium' },
  INSUFFICIENT: { label: 'Insufficient evidence', classes: 'bg-risk-high-bg text-risk-high' },
};

function formatObserved(v: unknown, _unit: string): string {
  if (v === null || v === undefined) return 'Not reported';
  if (typeof v === 'boolean') return v ? 'Yes' : 'No';
  if (typeof v === 'number') return Number.isInteger(v) ? v.toString() : v.toFixed(3);
  return String(v);
}

function formatRange(low: number | null, high: number | null, op: string, unit: string): string {
  if (op === 'is_true') return 'Must be reported';
  if (low !== null && high !== null) return `${low} to ${high} ${unit}`.trim();
  if (low !== null) return `≥ ${low} ${unit}`.trim();
  if (high !== null) return `≤ ${high} ${unit}`.trim();
  return '—';
}

function IllustrativeChip({ isIllustrative }: { isIllustrative: boolean }) {
  if (!isIllustrative) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] text-brand-700">
        <Sparkles className="size-3" aria-hidden /> Verified reference
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-risk-medium-bg px-2 py-0.5 text-[11px] text-risk-medium"
      title="Reference is derived from the Kshetrapal synthetic generator. Not a real-world agronomic standard.">
      <FlaskConical className="size-3" aria-hidden /> Illustrative benchmark
    </span>
  );
}

// ── Benchmark comparison section ────────────────────────────────────────────

export function BenchmarkComparison({ ai }: { ai: AIBlock | null }) {
  if (!ai || ai.benchmarks.length === 0) return <Unavailable />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-soft">
        Observed values are compared with the acceptable range for the comparison crop
        <strong className="mx-1">{ai.comparisonCrop ?? '(unspecified)'}</strong>
        and district <strong>{ai.districtCode ?? '—'}</strong>. Benchmarks marked
        <em className="mx-1">illustrative</em>
        come from the Kshetrapal Phase 2 synthetic generator, not real-world agronomic standards.
      </p>
      <div className="overflow-hidden rounded-xl border border-line">
        <table className="w-full text-sm">
          <thead className="bg-surface text-xs uppercase tracking-wide text-ink-muted">
            <tr>
              <th className="px-3 py-2 text-left">Indicator</th>
              <th className="px-3 py-2 text-left">Observed</th>
              <th className="px-3 py-2 text-left">Expected</th>
              <th className="px-3 py-2 text-left">Deviation</th>
              <th className="px-3 py-2 text-left">Status</th>
              <th className="px-3 py-2 text-left">Source</th>
            </tr>
          </thead>
          <tbody>
            {ai.benchmarks.map((b) => {
              const status = STATUS_TONE[b.status];
              const deviation = b.deviationPct === null ? '—'
                : `${b.deviationPct > 0 && !b.reason.includes('within') ? '+' : ''}${b.deviationPct.toFixed(1)}%`;
              return (
                <tr key={b.indicatorId} className="border-t border-line align-top">
                  <td className="px-3 py-3">
                    <div className="font-medium text-ink">{b.label}</div>
                    {b.note && <div className="mt-1 text-xs text-ink-muted">{b.note}</div>}
                  </td>
                  <td className="px-3 py-3"><span className="font-mono text-sm">{formatObserved(b.observedValue, b.unit)}</span>
                    {b.unit && <div className="text-xs text-ink-muted">{b.unit}</div>}</td>
                  <td className="px-3 py-3">{formatRange(b.expectedRange.low, b.expectedRange.high, b.op, b.unit)}</td>
                  <td className="px-3 py-3"><DeviationBar row={b} /><div className="mt-1 text-xs text-ink-soft">{deviation}</div></td>
                  <td className="px-3 py-3"><Badge className={status.classes}>{status.label}</Badge></td>
                  <td className="px-3 py-3 text-xs text-ink-soft">
                    <div>{b.source.id}</div>
                    <div className="mt-1"><IllustrativeChip isIllustrative={b.source.isIllustrative} /></div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DeviationBar({ row }: { row: BenchmarkRow }) {
  if (row.status === 'INSUFFICIENT_DATA' || row.deviationPct === null) {
    return <div className="h-1.5 w-24 rounded-full bg-surface" aria-hidden />;
  }
  const pct = Math.min(100, Math.abs(row.deviationPct));
  const good = row.status === 'MEETS';
  return (
    <div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface" aria-hidden>
      <div className={`h-full ${good ? 'bg-brand-500' : SEVERITY_TONE[row.severity].dot}`}
        style={{ width: `${good ? 100 : pct}%` }} />
    </div>
  );
}

// ── YES / NO findings section ───────────────────────────────────────────────

export function BenchmarkFindings({ ai }: { ai: AIBlock | null }) {
  if (!ai || ai.findings.length === 0) return <Unavailable />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-soft">
        Each benchmark produces a clear verdict on the agricultural evidence. These verdicts describe agricultural
        conditions only and are <strong>not</strong> loan approvals or rejections.
      </p>
      <ul className="space-y-3">
        {ai.findings.map((f) => {
          const tone = FINDING_TONE[f.finding];
          return (
            <li key={f.indicatorId} className="rounded-xl border border-line bg-panel p-4 shadow-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${tone.classes}`}>
                  {tone.icon} {tone.label}
                </span>
                <span className="text-sm font-medium text-ink">{f.label}</span>
                <span className="ml-auto text-xs text-ink-muted">Severity: {SEVERITY_TONE[f.severity].label}</span>
              </div>
              <p className="mt-2 text-sm text-ink-soft">{f.reason}</p>
              <p className="mt-2 text-xs text-ink-muted">Source: {f.benchmarkSourceId}
                <span className="ml-2"><IllustrativeChip isIllustrative={f.isIllustrativeBenchmark} /></span></p>
            </li>
          );
        })}
      </ul>
      <p className="rounded-md bg-surface px-3 py-2 text-xs text-ink-soft">{ai.disclaimer}</p>
    </div>
  );
}

// ── Evidence quality section ────────────────────────────────────────────────

export function EvidenceQualityPanel({ ai }: { ai: AIBlock | null }) {
  const eq: EvidenceQuality | null | undefined = ai?.evidenceQuality;
  if (!ai || !eq) return <Unavailable />;
  const tone = EVIDENCE_TONE[eq.classification];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="text-3xl font-semibold text-ink tabular-nums">{eq.score}<span className="text-base text-ink-muted"> / 100</span></div>
        <Badge className={`${tone.classes} text-sm`}>{tone.label}</Badge>
      </div>
      <p className="text-sm text-ink-soft">{eq.explanation}</p>
      <div className="overflow-hidden rounded-xl border border-line">
        <table className="w-full text-sm">
          <thead className="bg-surface text-xs uppercase tracking-wide text-ink-muted">
            <tr>
              <th className="px-3 py-2 text-left">Factor</th>
              <th className="px-3 py-2 text-right">Score (0–1)</th>
              <th className="px-3 py-2 text-right">Weight</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(eq.factors).map(([k, v]) => (
              <tr key={k} className="border-t border-line">
                <td className="px-3 py-2 text-ink">{factorLabel(k)}</td>
                <td className="px-3 py-2 text-right font-mono">{v.toFixed(2)}</td>
                <td className="px-3 py-2 text-right text-ink-soft">{((eq.factorWeights[k] ?? 0) * 100).toFixed(0)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="rounded-md bg-surface px-3 py-2 text-xs text-ink-soft">
        <Info className="mr-1 inline size-3" aria-hidden />
        Evidence quality measures the data behind the comparison. It is not model accuracy and it is not the risk
        probability; see the Risk estimate and Model sections for those.
      </p>
    </div>
  );
}

const FACTOR_LABELS: Record<string, string> = {
  data_completeness: 'Data completeness (benchmarks with values)',
  source_verification: 'Source verification (real vs synthetic/user-supplied)',
  observation_recency: 'Observation recency',
  coverage_sufficient_share: 'Indicator-group coverage',
  missing_or_estimated_values: 'Non-imputed values',
  available_indicator_count: 'Available indicator breadth',
};
function factorLabel(k: string): string { return FACTOR_LABELS[k] ?? k.replace(/_/g, ' '); }

// ── Red flags section ───────────────────────────────────────────────────────

export function RedFlagsPanel({ ai }: { ai: AIBlock | null }) {
  if (!ai) return <Unavailable />;
  if (ai.redFlags.length === 0) {
    return (
      <div className="rounded-xl border border-line bg-panel p-4 text-sm text-ink-soft">
        No benchmark produced a moderate, high or critical deviation. Evidence gaps are tracked under
        Evidence quality rather than as red flags.
      </div>
    );
  }
  const counts = countBy(ai.redFlags, (f) => f.severity);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-xs">
        {(['critical', 'high', 'moderate', 'low'] as const).map((s) => (
          counts[s] ? (
            <span key={s} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 ${SEVERITY_TONE[s].classes}`}>
              <ShieldAlert className="size-3" aria-hidden /> {SEVERITY_TONE[s].label}: {counts[s]}
            </span>
          ) : null
        ))}
      </div>
      <ul className="space-y-3">
        {ai.redFlags.map((f: RedFlag) => (
          <li key={f.indicatorId} className="rounded-xl border border-line bg-panel p-4 shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`inline-flex size-2.5 rounded-full ${SEVERITY_TONE[f.severity].dot}`} aria-hidden />
              <span className="font-medium text-ink">{f.label}</span>
              <Badge className={SEVERITY_TONE[f.severity].classes}>{SEVERITY_TONE[f.severity].label}</Badge>
              <span className="ml-auto text-xs text-ink-muted">{f.sourceId}</span>
            </div>
            <dl className="mt-3 grid grid-cols-1 gap-3 text-sm md:grid-cols-4">
              <div><dt className="text-xs text-ink-muted">Observed</dt><dd className="font-mono">{formatObserved(f.observedValue, '')}</dd></div>
              <div><dt className="text-xs text-ink-muted">Expected</dt><dd>{f.expected}</dd></div>
              <div><dt className="text-xs text-ink-muted">Deviation</dt>
                <dd className="font-mono">{f.deviationPct !== null ? `${f.deviationPct.toFixed(1)}%` : '—'}</dd></div>
              <div><dt className="text-xs text-ink-muted">Reason</dt><dd>{f.reason}</dd></div>
            </dl>
            <p className="mt-3 text-sm text-ink-soft"><strong>Follow up:</strong> {f.recommendedFollowUp}</p>
            <p className="mt-2 text-xs text-ink-muted">
              <IllustrativeChip isIllustrative={f.isIllustrativeBenchmark} />
            </p>
          </li>
        ))}
      </ul>
      <p className="rounded-md bg-surface px-3 py-2 text-xs text-ink-soft">
        Missing data is not treated as a confirmed agricultural failure; it appears in Evidence quality, not here.
      </p>
    </div>
  );
}

function countBy<T, K extends string>(xs: T[], f: (x: T) => K): Partial<Record<K, number>> {
  const out: Partial<Record<K, number>> = {};
  for (const x of xs) {
    const k = f(x);
    out[k] = (out[k] ?? 0) + 1;
  }
  return out;
}

function Unavailable() {
  return (
    <div className="rounded-xl border border-dashed border-line bg-surface p-4 text-sm text-ink-soft">
      Agricultural-intelligence block is not available on this assessment.
    </div>
  );
}
