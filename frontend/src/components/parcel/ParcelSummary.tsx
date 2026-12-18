import type { ParcelResponse } from '../../api/types';
import { formatDateTime, formatNumber, humanize } from '../../lib/format';
import { KeyValue } from '../ui/PageHeader';

export function ParcelSummary({ parcel, showWkt = false }: { parcel: ParcelResponse; showWkt?: boolean }) {
  const loc = [parcel.location.villageName, parcel.location.districtName, parcel.location.stateName].filter(Boolean).join(', ');
  return (
    <div className="space-y-4">
      <KeyValue columns={3} items={[
        ['Parcel ID', <span key="p" className="font-mono">{parcel.parcelId}</span>],
        ['Location', loc || 'Not recorded'],
        ['Soil type', parcel.soilType ? humanize(parcel.soilType) : 'Not recorded'],
        ['Geodesic area (computed)', `${formatNumber(parcel.geodesicAreaHa, 4)} ha`],
        ['Recorded area (declared)', parcel.recordedAreaHa == null ? 'Not recorded' : `${formatNumber(parcel.recordedAreaHa, 4)} ha`],
        ['Centroid (lon, lat)', `${parcel.centroid.lon.toFixed(6)}, ${parcel.centroid.lat.toFixed(6)}`],
        ['Coordinate system', parcel.crs],
        ['Registered', formatDateTime(parcel.createdAt)],
        ['Last updated', formatDateTime(parcel.updatedAt)],
      ]} />
      {showWkt && (
        <details className="rounded-lg border border-line">
          <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink">Boundary (WKT, as stored)</summary>
          <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-all border-t border-line bg-surface px-3 py-2 font-mono text-xs text-ink-soft">{parcel.boundaryWkt}</pre>
        </details>
      )}
    </div>
  );
}
