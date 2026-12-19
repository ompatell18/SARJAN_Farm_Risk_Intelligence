import { AlertTriangle, CheckCircle2, CircleDashed, Info } from 'lucide-react';
import type { ReactNode } from 'react';
import { formatNumber } from '../../lib/format';
import { vertexCount, type ParcelGeometry } from '../../lib/geo';
import { basemap, type BasemapId } from '../map/basemaps';
import { cx } from '../ui/cx';

export type ValidationState =
  | { kind: 'none' }
  | { kind: 'stored' }                                   // validated and stored by the API (PostGIS)
  | { kind: 'preview-ok' }                               // passes browser checks; the API decides on registration
  | { kind: 'preview-errors'; errors: string[] }
  | { kind: 'api-rejected'; errors: string[] };

export interface ParcelInfo {
  parcelId: string | null;
  village: string | null;
  district: string | null;
  state: string | null;
  geometry: ParcelGeometry | null;
  /** Area and centroid: `authoritative` = values computed by the API (PostGIS); otherwise a browser estimate. */
  areaHa: number | null;
  centroid: { lon: number; lat: number } | null;
  authoritative: boolean;
  declaredAreaHa: number | null;
  validation: ValidationState;
}

export function ParcelInfoPanel({ info, layer }: { info: ParcelInfo; layer: BasemapId }) {
  const est = !info.authoritative;
  const diff = info.areaHa != null && info.declaredAreaHa != null ? info.areaHa - info.declaredAreaHa : null;
  const diffPct = diff != null && info.declaredAreaHa ? (diff / info.declaredAreaHa) * 100 : null;
  const location = [info.village, info.district, info.state];
  return (
    <aside aria-label="Parcel information" className="space-y-4 rounded-xl border border-line bg-panel p-4 shadow-sm">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Parcel</p>
        <p className="mt-0.5 break-all font-mono text-sm font-semibold text-ink">{info.parcelId || <span className="font-sans font-normal text-ink-muted">Not entered</span>}</p>
      </div>
      <ValidationBadge v={info.validation} />
      <dl className="grid grid-cols-1 gap-x-3 gap-y-2.5 text-sm">
        <Row label="Village">{location[0] ?? <Muted>Not recorded</Muted>}</Row>
        <Row label="District">{location[1] ?? <Muted>Not recorded</Muted>}</Row>
        <Row label="State">{location[2] ?? <Muted>Not recorded</Muted>}</Row>
        <Row label={est ? 'Area (browser estimate)' : 'Area (computed by API)'}>
          {info.areaHa == null ? <Muted>—</Muted> : <>{est && '≈ '}{formatNumber(info.areaHa, 4)} ha</>}
        </Row>
        <Row label="Declared area">{info.declaredAreaHa == null ? <Muted>Not supplied</Muted> : `${formatNumber(info.declaredAreaHa, 4)} ha`}</Row>
        <Row label="Area difference">
          {diff == null ? <Muted>—</Muted> : (
            <span className={cx(Math.abs(diffPct ?? 0) > 10 && 'text-risk-medium font-medium')}>
              {diff >= 0 ? '+' : '−'}{formatNumber(Math.abs(diff), 4)} ha{diffPct != null && ` (${diffPct >= 0 ? '+' : '−'}${Math.abs(diffPct).toFixed(1)} %)`}
            </span>
          )}
        </Row>
        <Row label={est ? 'Centroid (estimate)' : 'Centroid'}>
          {info.centroid ? <span className="font-mono text-xs">{Math.abs(info.centroid.lat).toFixed(6)}° {info.centroid.lat >= 0 ? 'N' : 'S'}, {Math.abs(info.centroid.lon).toFixed(6)}° {info.centroid.lon >= 0 ? 'E' : 'W'}</span> : <Muted>—</Muted>}
        </Row>
        <Row label="Geometry">
          {info.geometry ? `${info.geometry.type} · ${vertexCount(info.geometry)} vertices` : <Muted>None</Muted>}
        </Row>
        <Row label="Coordinate system">EPSG:4326 (WGS 84)</Row>
        <Row label="Map layer">{basemap(layer).label}</Row>
      </dl>
      {est && info.areaHa != null && (
        <p className="flex gap-1.5 text-xs text-ink-muted"><Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          The official area and centroid are computed by the Kshetrapal API (PostGIS, geodesic) when the parcel is registered.</p>
      )}
    </aside>
  );
}

function ValidationBadge({ v }: { v: ValidationState }) {
  if (v.kind === 'none') return <Status icon={<CircleDashed className="size-4" />} tone="muted" title="No boundary yet" />;
  if (v.kind === 'stored') return <Status icon={<CheckCircle2 className="size-4" />} tone="ok" title="Validated and stored by the API" detail="PostGIS checked validity and computed the area." />;
  if (v.kind === 'preview-ok') return <Status icon={<CheckCircle2 className="size-4" />} tone="info" title="Passes browser checks" detail="Final validation happens in the API on registration." />;
  return (
    <Status icon={<AlertTriangle className="size-4" />} tone="error" title={v.kind === 'api-rejected' ? 'Rejected by the API' : 'Boundary has problems'}
      detail={<ul className="list-disc pl-4">{v.errors.slice(0, 4).map((e) => <li key={e}>{e}</li>)}</ul>} />
  );
}

function Status({ icon, tone, title, detail }: { icon: ReactNode; tone: 'ok' | 'info' | 'error' | 'muted'; title: string; detail?: ReactNode }) {
  const tones = { ok: 'bg-risk-low-bg text-risk-low', info: 'bg-info-bg text-info', error: 'bg-risk-high-bg text-risk-high', muted: 'bg-surface text-ink-muted' };
  return (
    <div role="status" aria-label={`Boundary validation: ${title}`} className={cx('rounded-lg px-3 py-2 text-sm', tones[tone])}>
      <p className="flex items-center gap-1.5 font-medium">{icon}{title}</p>
      {detail && <div className="mt-1 text-xs">{detail}</div>}
    </div>
  );
}

const Row = ({ label, children }: { label: string; children: ReactNode }) => (
  <div className="flex items-baseline justify-between gap-3 border-b border-line/70 pb-1.5 last:border-0">
    <dt className="shrink-0 text-xs text-ink-muted">{label}</dt>
    <dd className="text-right text-ink">{children}</dd>
  </div>
);
const Muted = ({ children }: { children: ReactNode }) => <span className="text-ink-muted">{children}</span>;
