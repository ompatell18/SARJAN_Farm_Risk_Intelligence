import { ChevronDown, ChevronRight, FlaskConical, Search, Sprout, Cloud, Droplets, Route as RouteIcon, Banknote, Layers } from 'lucide-react';
import { useMemo, useState } from 'react';
import type { EngineView, ProvenanceGroup } from '../../lib/engine';
import { featureLabel } from '../../lib/engine';
import { formatNumber, humanize } from '../../lib/format';
import { Badge } from '../ui/Badge';
import { EmptyState } from '../ui/Feedback';
import { Input, Select } from '../ui/Form';
import { cx } from '../ui/cx';

type CategoryKey = 'vegetation' | 'weather' | 'irrigation' | 'market' | 'loan' | 'other';

interface Category { key: CategoryKey; label: string; icon: typeof Sprout; provenanceKey: string | null; match: (name: string) => boolean }

const CATEGORIES: Category[] = [
  { key: 'vegetation', label: 'Vegetation & crop health', icon: Sprout, provenanceKey: 'seasonal_ndvi',
    match: (n) => /^(ndvi|vigour|poor_vigour|cropped|fallow|crop_diversity|primary_crop)/.test(n) },
  { key: 'weather', label: 'Rainfall, drought & heat', icon: Cloud,  provenanceKey: 'rainfall_drought',
    match: (n) => /^(rainfall|drought|severe_drought|tmax|heat_stress)/.test(n) },
  { key: 'irrigation', label: 'Irrigation & water', icon: Droplets, provenanceKey: 'irrigation',
    match: (n) => /^(irrigation|irrigated|water_)/.test(n) },
  { key: 'market', label: 'Market & road access', icon: RouteIcon, provenanceKey: 'market_road_access',
    match: (n) => /(market|road|distance_to)/.test(n) },
  { key: 'loan', label: 'Loan terms & economics', icon: Banknote, provenanceKey: null,
    match: (n) => /^(loan_|scale_of_finance|financed)/.test(n) },
  { key: 'other', label: 'Soil, parcel & other', icon: Layers, provenanceKey: null, match: () => true },
];

function categorize(name: string): Category {
  for (const c of CATEGORIES) if (c.match(name)) return c;
  return CATEGORIES[CATEGORIES.length - 1]!;
}

type Status = 'available' | 'missing' | 'imputed' | 'unavailable';

interface FeatureRow {
  name: string;
  label: string;
  value: unknown;
  category: Category;
  status: Status;
  missing: boolean;
  imputed: boolean;
  source: ProvenanceGroup | null;
  synthetic: boolean;
}

const UNIT_HINTS: Record<string, string> = {
  rainfall_dev_mean_pct: '%', rainfall_dev_std_pct: '%', rainfall_dev_min_pct: '%',
  tmax_mean_c: '°C', tmax_anomaly_std_c: '°C',
  distance_to_market_km: 'km', distance_to_paved_road_km: 'km',
  loan_amount_per_ha: '₹/ha', scale_of_finance_inr_ha: '₹/ha', loan_amount_inr: '₹',
  farm_area_ha: 'ha', irrigated_area_fraction: '',
};

function buildRows(view: EngineView, canonical: string[]): FeatureRow[] {
  const features = view.features ?? {};
  const missing = new Set(view.missingFeatures);
  const imputed = new Set(view.provenance.imputedValues);
  const provByKey = new Map(view.provenance.groups.map((g) => [g.key, g] as const));
  const names = canonical.length > 0 ? canonical : Object.keys(features);
  return names.map((name) => {
    const value = (features as Record<string, unknown>)[name];
    const isMissing = missing.has(name);
    const isImputed = imputed.has(name);
    const absent = (value === null || value === undefined);
    const status: Status = isImputed ? 'imputed' : isMissing ? 'missing' : absent ? 'unavailable' : 'available';
    const category = categorize(name);
    const source = category.provenanceKey ? provByKey.get(category.provenanceKey) ?? null : null;
    return {
      name, label: featureLabel(name), value, category, status,
      missing: isMissing, imputed: isImputed, source, synthetic: source?.isSynthetic === true,
    };
  });
}

const STATUS_TONE: Record<Status, { label: string; tone: 'brand' | 'medium' | 'high' | 'outline' }> = {
  available: { label: 'Calculated', tone: 'brand' },
  imputed: { label: 'Imputed', tone: 'medium' },
  missing: { label: 'Missing', tone: 'high' },
  unavailable: { label: 'Not available', tone: 'outline' },
};

/**
 * 59-feature table driven by the engine `features` dict. The canonical names come from GET /model-info so the
 * list matches the model exactly; a feature the engine did not return reads "Not available", never 0.
 */
export function FeatureTable({ view, canonical }: { view: EngineView; canonical: string[] }) {
  const rows = useMemo(() => buildRows(view, canonical), [view, canonical]);
  const [q, setQ] = useState('');
  const [cat, setCat] = useState<'all' | CategoryKey>('all');
  const [sort, setSort] = useState<'cat' | 'name' | 'status'>('cat');
  const [expanded, setExpanded] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows.filter((r) => {
      if (cat !== 'all' && r.category.key !== cat) return false;
      if (!needle) return true;
      return r.name.toLowerCase().includes(needle) || r.label.toLowerCase().includes(needle);
    }).sort((a, b) => {
      if (sort === 'name') return a.label.localeCompare(b.label);
      if (sort === 'status') return a.status.localeCompare(b.status);
      return a.category.label.localeCompare(b.category.label) || a.label.localeCompare(b.label);
    });
  }, [rows, q, cat, sort]);

  const counts = useMemo(() => {
    const out: Record<Status, number> = { available: 0, imputed: 0, missing: 0, unavailable: 0 };
    for (const r of rows) out[r.status]++;
    return out;
  }, [rows]);

  if (rows.length === 0) {
    return <EmptyState title="No model features available">The engine did not return feature values for this assessment.</EmptyState>;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 rounded-lg border border-line-strong bg-panel px-2">
          <Search className="size-4 text-ink-muted" aria-hidden />
          <Input placeholder="Search feature name or label…" value={q} onChange={(e) => setQ(e.target.value)}
            className="h-9 w-56 border-none focus:ring-0" />
        </div>
        <Select value={cat} onChange={(e) => setCat(e.target.value as 'all' | CategoryKey)} className="h-9 w-56">
          <option value="all">All categories ({rows.length})</option>
          {CATEGORIES.map((c) => {
            const n = rows.filter((r) => r.category.key === c.key).length;
            return <option key={c.key} value={c.key} disabled={n === 0}>{c.label} ({n})</option>;
          })}
        </Select>
        <Select value={sort} onChange={(e) => setSort(e.target.value as 'cat' | 'name' | 'status')} className="h-9 w-44">
          <option value="cat">Sort: Category</option>
          <option value="name">Sort: Name</option>
          <option value="status">Sort: Availability</option>
        </Select>
        <div className="ml-auto flex flex-wrap items-center gap-2 text-xs text-ink-muted">
          <Badge tone="brand">{counts.available} calculated</Badge>
          {counts.imputed > 0 && <Badge tone="medium">{counts.imputed} imputed</Badge>}
          {counts.missing > 0 && <Badge tone="high">{counts.missing} missing</Badge>}
          {counts.unavailable > 0 && <Badge tone="outline">{counts.unavailable} not available</Badge>}
        </div>
      </div>

      <div className="overflow-hidden rounded-xl border border-line">
        <table className="w-full text-sm">
          <thead className="bg-surface text-xs uppercase tracking-wide text-ink-muted">
            <tr>
              <th className="w-8 px-2 py-2"></th>
              <th className="px-3 py-2 text-left">Feature</th>
              <th className="px-3 py-2 text-left">Category</th>
              <th className="px-3 py-2 text-right">Value</th>
              <th className="px-3 py-2 text-left">Status</th>
              <th className="px-3 py-2 text-left">Source</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-6 text-center text-sm text-ink-muted">No features match this filter.</td></tr>
            )}
            {filtered.map((r) => {
              const Icon = r.category.icon;
              const isOpen = expanded === r.name;
              const tone = STATUS_TONE[r.status];
              const unit = UNIT_HINTS[r.name] ?? '';
              return (
                <RowFragment key={r.name} row={r} isOpen={isOpen}
                  onToggle={() => setExpanded(isOpen ? null : r.name)} Icon={Icon} tone={tone} unit={unit} />
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-ink-muted">
        {counts.imputed + counts.missing > 0 && 'Imputed values were estimated by the engine; missing values were not provided by any data source. '}
        Canonical feature names come from the model manifest; values come from the assessment engine response.
      </p>
    </div>
  );
}

function RowFragment({ row, isOpen, onToggle, Icon, tone, unit }:
  { row: FeatureRow; isOpen: boolean; onToggle: () => void; Icon: typeof Sprout; tone: (typeof STATUS_TONE)[Status]; unit: string }) {
  return (
    <>
      <tr className={cx('border-t border-line align-top transition-colors hover:bg-surface/60',
        row.status === 'missing' && 'bg-risk-high-bg/20', row.status === 'imputed' && 'bg-risk-medium-bg/20')}>
        <td className="px-2 py-2.5 text-center">
          <button type="button" onClick={onToggle} aria-label={isOpen ? 'Collapse' : 'Expand'}
            className="rounded p-1 text-ink-muted hover:bg-brand-50 hover:text-brand-700">
            {isOpen ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
          </button>
        </td>
        <td className="px-3 py-2.5">
          <div className="font-medium text-ink">{row.label}</div>
          <code className="font-mono text-[11px] text-ink-muted">{row.name}</code>
        </td>
        <td className="px-3 py-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs text-ink-soft"><Icon className="size-3.5" aria-hidden />{row.category.label}</span>
        </td>
        <td className="px-3 py-2.5 text-right font-mono text-sm text-ink">
          {row.status === 'missing' || row.status === 'unavailable'
            ? <span className="italic text-ink-muted">Not available</span>
            : <>{formatNumber(row.value)}{unit && <span className="ml-1 text-xs text-ink-muted">{unit}</span>}</>}
        </td>
        <td className="px-3 py-2.5"><Badge tone={tone.tone}>{tone.label}</Badge></td>
        <td className="px-3 py-2.5 text-xs text-ink-soft">
          {row.source ? (
            <div className="flex items-center gap-1.5">
              <span>{row.source.source ?? humanize(row.source.sourceType)}</span>
              {row.synthetic && (
                <span className="inline-flex items-center gap-1 rounded-full bg-risk-medium-bg px-1.5 py-0.5 text-[11px] text-risk-medium">
                  <FlaskConical className="size-3" aria-hidden /> Synthetic
                </span>
              )}
            </div>
          ) : <span className="text-ink-muted">—</span>}
        </td>
      </tr>
      {isOpen && (
        <tr className="border-t border-line bg-surface/40">
          <td></td>
          <td colSpan={5} className="px-4 py-3 text-xs text-ink-soft">
            <div className="grid gap-3 md:grid-cols-3">
              <div><div className="text-ink-muted">Feature key</div><code className="font-mono">{row.name}</code></div>
              <div><div className="text-ink-muted">Category</div>{row.category.label}</div>
              <div><div className="text-ink-muted">Status</div>{tone.label}{row.imputed && ' · imputed'}{row.missing && ' · missing'}</div>
              {row.source && (
                <>
                  <div><div className="text-ink-muted">Provenance</div>{row.source.source ?? '—'} ({humanize(row.source.sourceType)})</div>
                  <div><div className="text-ink-muted">Method</div>{humanize(row.source.method) || '—'}</div>
                  <div><div className="text-ink-muted">Coverage</div>
                    {row.source.coverageSufficient === null ? '—' : row.source.coverageSufficient ? 'Sufficient' : 'Insufficient'}
                  </div>
                </>
              )}
              {row.source && row.source.notes.length > 0 && (
                <div className="md:col-span-3"><div className="text-ink-muted">Notes</div>{row.source.notes.join(' · ')}</div>
              )}
              {row.source && row.source.warnings.length > 0 && (
                <div className="md:col-span-3 text-risk-medium">{row.source.warnings.join(' · ')}</div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export { CATEGORIES as FEATURE_CATEGORIES };
