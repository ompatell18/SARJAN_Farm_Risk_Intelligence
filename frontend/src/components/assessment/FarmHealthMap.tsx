/**
 * Farm Health Map.
 *
 * The project has no per-pixel satellite data (NDVI and other indicators are measured per parcel per season),
 * so this is not a pixel-level heatmap. It is a **parcel-level choropleth**: the parcel polygon is drawn on
 * the real basemap and tinted according to the chosen indicator's single observed value. Below it, a strip of
 * SVG small-multiples shows the parcel shape coloured by each season's NDVI, so spatial context (district,
 * map) and temporal variation (per-season colour) are both visible.
 *
 * The legend matches the active indicator's own thresholds (the ones the benchmark registry documents).
 * Unavailable observations show in grey, never guessed.
 */
import { useMemo, useState } from 'react';
import { useParcel } from '../../api/queries';
import type { EngineView, IndicatorGroup } from '../../lib/engine';
import { type ParcelGeometry, parseWkt } from '../../lib/geo';
import { ParcelMap } from '../map/ParcelMap';
import type { BasemapId } from '../map/basemaps';

export type HealthLayerId = 'vegetation' | 'drought' | 'irrigation' | 'water';

interface HealthLayer {
  id: HealthLayerId;
  label: string;
  section: string;           // engine section key
  valueKey: string;          // numeric value to colour by
  format: (v: number) => string;
  /** Threshold stops; must be ordered low→high. Each stop's colour applies when the value is ≤ stop.max. */
  stops: Array<{ max: number; color: string; label: string }>;
  description: string;
}

const COLORS = {
  severe: '#991b1b',     // dark red
  high: '#dc2626',       // red
  moderate: '#f97316',   // orange
  caution: '#f59e0b',    // amber
  good: '#86efac',       // light green
  excellent: '#166534',  // dark green
  unknown: '#cbd5e1',    // slate
};

const LAYERS: HealthLayer[] = [
  {
    id: 'vegetation',
    label: 'Vegetation health (NDVI)',
    section: 'seasonal_ndvi',
    valueKey: 'ndvi_mean_5s',
    format: (v) => v.toFixed(2),
    stops: [
      { max: 0.20, color: COLORS.severe,    label: '≤ 0.20 severe stress' },
      { max: 0.30, color: COLORS.high,      label: '≤ 0.30 poor' },
      { max: 0.40, color: COLORS.moderate,  label: '≤ 0.40 moderate' },
      { max: 0.55, color: COLORS.caution,   label: '≤ 0.55 fair' },
      { max: 0.70, color: COLORS.good,      label: '≤ 0.70 healthy' },
      { max: 1.00, color: COLORS.excellent, label: '> 0.70 excellent' },
    ],
    description: 'Mean NDVI over the five observed seasons; higher is healthier canopy.',
  },
  {
    id: 'drought',
    label: 'Drought exposure',
    section: 'rainfall_drought',
    valueKey: 'drought_index_mean',
    format: (v) => v.toFixed(2),
    stops: [
      { max: 0.10, color: COLORS.excellent, label: '≤ 0.10 no drought' },
      { max: 0.20, color: COLORS.good,      label: '≤ 0.20 mild' },
      { max: 0.30, color: COLORS.caution,   label: '≤ 0.30 within Kshetrapal limit' },
      { max: 0.45, color: COLORS.moderate,  label: '≤ 0.45 elevated' },
      { max: 0.70, color: COLORS.high,      label: '≤ 0.70 high' },
      { max: 1.00, color: COLORS.severe,    label: '> 0.70 severe' },
    ],
    description: 'Mean drought index across the observed seasons; higher is worse.',
  },
  {
    id: 'irrigation',
    label: 'Irrigation reliability',
    section: 'irrigation',
    valueKey: 'irrigation_reliability',
    format: (v) => v.toFixed(2),
    stops: [
      { max: 0.25, color: COLORS.severe,    label: '≤ 0.25 very unreliable' },
      { max: 0.40, color: COLORS.high,      label: '≤ 0.40 unreliable' },
      { max: 0.55, color: COLORS.caution,   label: '≤ 0.55 below benchmark' },
      { max: 0.70, color: COLORS.good,      label: '≤ 0.70 acceptable' },
      { max: 0.85, color: COLORS.excellent, label: '≤ 0.85 reliable' },
      { max: 1.00, color: COLORS.excellent, label: '> 0.85 highly reliable' },
    ],
    description: 'Share of the crop\'s seasonal water demand reliably met by the irrigation source.',
  },
  {
    id: 'water',
    label: 'Water availability index',
    section: 'irrigation',
    valueKey: 'water_availability_index',
    format: (v) => v.toFixed(2),
    stops: [
      { max: 0.25, color: COLORS.severe,    label: '≤ 0.25 severe deficit' },
      { max: 0.40, color: COLORS.high,      label: '≤ 0.40 deficit' },
      { max: 0.50, color: COLORS.moderate,  label: '≤ 0.50 below benchmark' },
      { max: 0.65, color: COLORS.caution,   label: '≤ 0.65 fair' },
      { max: 0.80, color: COLORS.good,      label: '≤ 0.80 adequate' },
      { max: 1.00, color: COLORS.excellent, label: '> 0.80 abundant' },
    ],
    description: 'Combined measure of rainfall availability and irrigation reliability.',
  },
];

function pickColor(layer: HealthLayer, value: number | null): { color: string; stop: typeof layer.stops[number] | null } {
  if (value === null || !Number.isFinite(value)) return { color: COLORS.unknown, stop: null };
  for (const s of layer.stops) {
    if (value <= s.max) return { color: s.color, stop: s };
  }
  const last = layer.stops[layer.stops.length - 1]!;
  return { color: last.color, stop: last };
}

interface FarmHealthMapProps {
  view: EngineView;
  /** Fallback: when the engine result does not carry `parcel.boundary_wkt`, the component fetches the stored
   *  parcel record (by this id) and uses its `boundaryWkt`. The engine value, when present, is always preferred. */
  parcelId?: string;
}

export function FarmHealthMap({ view, parcelId }: FarmHealthMapProps) {
  const [layerId, setLayerId] = useState<HealthLayerId>('vegetation');
  const [basemap, setBasemap] = useState<BasemapId>('satellite');

  const layer = LAYERS.find((l) => l.id === layerId)!;
  const engineWkt = useMemo(() => (
    view.parcel && typeof view.parcel.boundary_wkt === 'string' ? view.parcel.boundary_wkt as string : null
  ), [view.parcel]);
  // Only fetch when the engine did NOT return a boundary — hooks must run unconditionally, so pass undefined
  // (which makes the query disabled) instead of wrapping the call. No extra request when `engineWkt` is present.
  const fallbackParcel = useParcel(!engineWkt && parcelId ? parcelId : undefined);
  const fallbackWkt = fallbackParcel.data?.boundaryWkt ?? null;
  const geometry = useMemo(() => {
    const wkt = engineWkt ?? fallbackWkt;
    return wkt ? parseWkt(wkt).geometry : null;
  }, [engineWkt, fallbackWkt]);
  const loadingFallback = !engineWkt && !!parcelId && fallbackParcel.isPending;

  const group = findGroup(view.indicators, layer.section);
  const value = numericValue(group?.values, layer.valueKey);
  const pick = pickColor(layer, value);

  const ndviSeasons = useMemo(() => seasonsFor(view.indicators, 'seasonal_ndvi'), [view.indicators]);
  const vegLayer = LAYERS[0]!;

  return (
    <div className="space-y-5">
      <HonestyNotice />
      <div className="flex flex-wrap items-center gap-2">
        <div role="radiogroup" aria-label="Farm health indicator"
          className="inline-flex flex-wrap gap-1 rounded-lg border border-line-strong bg-surface p-0.5">
          {LAYERS.map((l) => (
            <button key={l.id} role="radio" aria-checked={layer.id === l.id} onClick={() => setLayerId(l.id)}
              className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                layer.id === l.id ? 'bg-brand-700 text-white shadow-sm' : 'text-ink-soft hover:bg-brand-50'}`}>
              {l.label}
            </button>
          ))}
        </div>
        <span className="ml-auto text-xs text-ink-muted">
          Observation: <strong className="font-mono text-ink">{value !== null ? layer.format(value) : 'Not reported'}</strong>
          {pick.stop && <> · {pick.stop.label}</>}
        </span>
      </div>

      {geometry ? (
        <ParcelMap geometry={geometry} basemap={basemap} onBasemapChange={setBasemap}
          fillColor={pick.color} fillOpacity={0.55} className="h-[22rem]"
          emptyMessage="This parcel has no boundary to colour." />
      ) : loadingFallback ? (
        <div className="rounded-xl border border-dashed border-line bg-surface p-6 text-sm text-ink-soft">
          Loading the parcel boundary…
        </div>
      ) : (
        <div className="rounded-xl border border-dashed border-line bg-surface p-6 text-sm text-ink-soft">
          No parcel boundary is available on this assessment, so there is nothing to colour.
        </div>
      )}

      <Legend layer={layer} activeColor={pick.color} />

      {geometry && ndviSeasons.length > 0 && (
        <section aria-labelledby="season-strip" className="space-y-2">
          <h3 id="season-strip" className="text-sm font-semibold text-ink">
            Per-season NDVI, same parcel
          </h3>
          <p className="text-xs text-ink-soft">
            NDVI is recorded per parcel per season (not per pixel), so each panel shows the same polygon tinted
            by that season's mean NDVI. Use this to compare seasons, not locations within the parcel.
          </p>
          <SeasonStrip geometry={geometry} seasons={ndviSeasons} layer={vegLayer} />
        </section>
      )}
    </div>
  );
}

// ── honesty notice (required by the "do not fake satellite / do not invent rasters" rule) ────────────

function HonestyNotice() {
  return (
    <div className="rounded-md border border-line bg-surface px-3 py-2 text-xs text-ink-soft">
      <strong>How to read this:</strong> this is a parcel-level colouring, not a pixel-level raster. Each indicator
      is measured per parcel per season by the Kshetrapal engine. No Sentinel-2 or other satellite image is being
      derived here; the basemap imagery is only context. Values marked <em>Not reported</em> are left in grey and
      are never estimated.
    </div>
  );
}

// ── legend ────────────────────────────────────────────────────────────────────

function Legend({ layer, activeColor }: { layer: HealthLayer; activeColor: string }) {
  return (
    <div>
      <p className="mb-2 text-xs text-ink-soft">{layer.description}</p>
      <ul className="flex flex-wrap gap-2 text-xs">
        {layer.stops.map((s) => (
          <li key={s.label} className={`flex items-center gap-1.5 rounded-md border px-2 py-1 ${
            s.color === activeColor ? 'border-ink/30 bg-panel' : 'border-line bg-surface'}`}>
            <span aria-hidden className="inline-block size-3 rounded" style={{ backgroundColor: s.color }} />
            {s.label}
          </li>
        ))}
        <li className="flex items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-1">
          <span aria-hidden className="inline-block size-3 rounded" style={{ backgroundColor: COLORS.unknown }} />
          Unavailable / not observed
        </li>
      </ul>
    </div>
  );
}

// ── per-season small multiples ───────────────────────────────────────────────

interface SeasonRow { seasonId: string; ndvi: number | null; imputed: boolean; cloudPct: number | null }

function SeasonStrip({ geometry, seasons, layer }:
                     { geometry: ParcelGeometry; seasons: SeasonRow[]; layer: HealthLayer }) {
  return (
    <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5">
      {seasons.map((s) => {
        const pick = pickColor(layer, s.ndvi);
        return (
          <li key={s.seasonId} className="rounded-lg border border-line bg-panel p-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-medium text-ink">{s.seasonId}</span>
              <span className="font-mono text-ink-soft">{s.ndvi !== null ? layer.format(s.ndvi) : '—'}</span>
            </div>
            <ParcelSparkPolygon geometry={geometry} fill={pick.color} />
            <p className="mt-1 text-[11px] text-ink-muted">
              {s.imputed ? 'Imputed by the engine' : s.cloudPct !== null ? `${s.cloudPct}% cloud-masked` : 'Observation'}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

function ParcelSparkPolygon({ geometry, fill }: { geometry: ParcelGeometry; fill: string }) {
  const rings = (geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates) as number[][][][];
  // Compute bbox across all parts
  const all = rings.flat(2) as unknown as number[][];
  const lons = all.map((p) => p[0] as number);
  const lats = all.map((p) => p[1] as number);
  const [minX, maxX] = [Math.min(...lons), Math.max(...lons)];
  const [minY, maxY] = [Math.min(...lats), Math.max(...lats)];
  const w = 120, h = 60, pad = 4;
  const span = Math.max(maxX - minX, maxY - minY) || 1;
  const sx = (x: number) => pad + ((x - minX) / span) * (w - 2 * pad);
  const sy = (y: number) => h - pad - ((y - minY) / span) * (h - 2 * pad);
  const path = rings.map((part) => part.map((ring) => {
    const pts = ring.map((p) => `${sx(p[0]!).toFixed(2)},${sy(p[1]!).toFixed(2)}`).join(' L');
    return `M${pts} Z`;
  }).join(' ')).join(' ');
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="mt-1 block h-14 w-full" role="img" aria-label="Parcel shape small-multiple">
      <path d={path} fill={fill} fillOpacity={0.75} stroke="#d97706" strokeWidth={1} />
    </svg>
  );
}

// ── helpers ───────────────────────────────────────────────────────────────────

function findGroup(groups: IndicatorGroup[], key: string): IndicatorGroup | undefined {
  return groups.find((g) => g.key === key);
}

function numericValue(values: Record<string, unknown> | undefined, key: string): number | null {
  if (!values || !(key in values)) return null;
  const v = values[key];
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

function seasonsFor(groups: IndicatorGroup[], key: string): SeasonRow[] {
  const g = findGroup(groups, key);
  if (!g) return [];
  return g.seasons.map((s) => {
    const sid = typeof s.season_id === 'string' ? s.season_id : '';
    const ndvi = typeof s.ndvi_mean === 'number' ? s.ndvi_mean : null;
    const imputed = s.imputed === true;
    const cloud = typeof s.cloud_masked_pct === 'number' ? s.cloud_masked_pct : null;
    return { seasonId: sid, ndvi, imputed, cloudPct: cloud };
  }).filter((s) => s.seasonId);
}
