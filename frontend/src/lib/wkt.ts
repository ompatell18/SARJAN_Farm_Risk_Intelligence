/**
 * Lightweight client-side checks for POLYGON / MULTIPOLYGON WKT (EPSG:4326, "longitude latitude").
 * They catch typing mistakes early; the backend (JTS + PostGIS) is the authoritative validator. The input
 * is never modified: no reordering, rounding, closing or repairing of coordinates.
 */
export interface WktCheck {
  ok: boolean;
  errors: string[];
  warnings: string[];
  vertexCount: number;
  type: 'POLYGON' | 'MULTIPOLYGON' | null;
}

const NUM = String.raw`[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?`;

export function checkWkt(raw: string): WktCheck {
  const errors: string[] = [];
  const warnings: string[] = [];
  const text = raw.trim();
  if (!text) return { ok: false, errors: ['Enter the parcel boundary as WKT.'], warnings, vertexCount: 0, type: null };
  const m = /^(POLYGON|MULTIPOLYGON)\s*(?:Z\s*|M\s*|ZM\s*)?\((.*)\)$/is.exec(text);
  if (!m) {
    return { ok: false, errors: ['The boundary must be a POLYGON((…)) or MULTIPOLYGON(((…))) in WKT.'], warnings, vertexCount: 0, type: null };
  }
  const type = m[1]!.toUpperCase() as 'POLYGON' | 'MULTIPOLYGON';
  const ringTexts = [...text.matchAll(/\(([^()]*)\)/g)].map((r) => r[1]!);
  if (ringTexts.length === 0) errors.push('No coordinate ring found.');
  let vertexCount = 0;
  ringTexts.forEach((ring, i) => {
    const label = ringTexts.length > 1 ? `Ring ${i + 1}` : 'The ring';
    const points = ring.split(',').map((p) => p.trim()).filter(Boolean);
    const coords: Array<[number, number]> = [];
    for (const p of points) {
      const parts = p.split(/\s+/);
      if (parts.length < 2 || !parts.every((x) => new RegExp(`^${NUM}$`).test(x))) {
        errors.push(`${label}: "${p.slice(0, 40)}" is not a "longitude latitude" pair.`);
        return;
      }
      coords.push([Number(parts[0]), Number(parts[1])]);
    }
    vertexCount += coords.length;
    if (coords.length < 4) errors.push(`${label} needs at least 4 points (3 corners plus the closing point).`);
    const first = coords[0];
    const last = coords[coords.length - 1];
    if (first && last && (first[0] !== last[0] || first[1] !== last[1])) {
      errors.push(`${label} is not closed: the last point must repeat the first point exactly.`);
    }
    for (const [lon, lat] of coords) {
      if (lon < -180 || lon > 180 || lat < -90 || lat > 90) {
        errors.push(`${label}: ${lon} ${lat} is outside longitude −180…180 / latitude −90…90.`);
        break;
      }
    }
    if (coords.length && coords.every(([lon, lat]) => lon >= 6 && lon <= 38 && lat >= 68 && lat <= 98)) {
      warnings.push(`${label}: the values look like "latitude longitude". WKT needs longitude first (India: ~68–98 E, 6–38 N). Nothing was changed.`);
    }
  });
  return { ok: errors.length === 0, errors: [...new Set(errors)], warnings: [...new Set(warnings)], vertexCount, type };
}
