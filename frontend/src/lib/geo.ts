/**
 * Parcel geometry helpers for the map (EPSG:4326, longitude latitude, GeoJSON axis order).
 *
 * Everything here is a PREVIEW. The Core API (JTS + PostGIS) stays authoritative for validity, the geodesic area
 * and the centroid; these functions only let the officer see the shape and catch mistakes before submitting.
 * Nothing silently repairs geometry: invalid input is reported, never "fixed".
 */
import { checkWkt } from './wkt';

export type Position = [number, number];
export type Ring = Position[];                       // closed: first position repeated at the end
export interface PolygonGeometry { type: 'Polygon'; coordinates: Ring[] }
export interface MultiPolygonGeometry { type: 'MultiPolygon'; coordinates: Ring[][] }
export type ParcelGeometry = PolygonGeometry | MultiPolygonGeometry;
export type BBox = [number, number, number, number]; // west, south, east, north

/** Same limits as the Core API (GeometryValidator + kshetrapal.geometry.* in application.yml). */
export const LIMITS = { minAreaHa: 0.01, maxAreaHa: 100, maxVertices: 10000, maxSpanDegrees: 1, maxWktLength: 200000 } as const;

export interface ParsedWkt { ok: boolean; geometry: ParcelGeometry | null; errors: string[]; warnings: string[] }

// ── WKT → GeoJSON ────────────────────────────────────────────────────────────────────────────────────────
/** Parses POLYGON / MULTIPOLYGON WKT. Uses the existing checkWkt rules first, so messages stay identical. */
export function parseWkt(text: string): ParsedWkt {
  const check = checkWkt(text);
  if (!check.ok) return { ok: false, geometry: null, errors: check.errors, warnings: check.warnings };
  try {
    const body = text.trim().replace(/^(MULTIPOLYGON|POLYGON)\s*(?:Z|M|ZM)?\s*/i, '');
    const nested = parseNested(body);
    const geometry: ParcelGeometry = check.type === 'POLYGON'
      ? { type: 'Polygon', coordinates: toRings(nested) }
      : { type: 'MultiPolygon', coordinates: (nested as Nested[]).map(toRings) };
    return { ok: true, geometry, errors: [], warnings: check.warnings };
  } catch (e) {
    return { ok: false, geometry: null, errors: [e instanceof Error ? e.message : 'Malformed WKT.'], warnings: check.warnings };
  }
}

type Nested = string | Nested[];
function parseNested(s: string): Nested {
  let i = 0;
  const read = (): Nested => {
    while (s[i] === ' ' || s[i] === '\n' || s[i] === '\r' || s[i] === '\t') i++;
    if (s[i] !== '(') throw new Error('Malformed WKT: expected "(".');
    i++;
    const items: Nested[] = [];
    let text = '';
    while (i < s.length) {
      const c = s[i]!;
      if (c === '(') { items.push(read()); continue; }
      if (c === ')') { i++; if (text.trim()) items.push(text.trim()); return items; }
      if (c === ',') { if (text.trim()) items.push(text.trim()); text = ''; i++; continue; }
      text += c; i++;
    }
    throw new Error('Malformed WKT: unbalanced parentheses.');
  };
  const out = read();
  if (s.slice(i).trim()) throw new Error('Malformed WKT: unexpected text after the geometry.');
  return out;
}

function toRings(n: Nested): Ring[] {
  if (!Array.isArray(n)) throw new Error('Malformed WKT: expected a list of rings.');
  return n.map((ring) => {
    if (!Array.isArray(ring) || ring.some((p) => typeof p !== 'string')) throw new Error('Malformed WKT: nested rings are not allowed here.');
    return (ring as string[]).map((p) => {
      const [x, y] = p.split(/\s+/).map(Number);
      return [x!, y!] as Position;
    });
  });
}

// ── GeoJSON → WKT ────────────────────────────────────────────────────────────────────────────────────────
/** 7 decimals ≈ 1 cm; trailing zeros dropped. Used only for shapes drawn on the map (typed WKT is sent as typed). */
export function formatCoord(v: number): string {
  return Number(v.toFixed(7)).toString();
}
const ringWkt = (r: Ring) => `(${r.map(([x, y]) => `${formatCoord(x)} ${formatCoord(y)}`).join(', ')})`;
const polyWkt = (rings: Ring[]) => `(${rings.map(ringWkt).join(', ')})`;

export function toWkt(g: ParcelGeometry): string {
  return g.type === 'Polygon' ? `POLYGON${polyWkt(g.coordinates)}` : `MULTIPOLYGON(${g.coordinates.map(polyWkt).join(', ')})`;
}

// ── measurements (preview) ───────────────────────────────────────────────────────────────────────────────
export const polygons = (g: ParcelGeometry): Ring[][] => (g.type === 'Polygon' ? [g.coordinates] : g.coordinates);

export function vertexCount(g: ParcelGeometry): number {
  return polygons(g).reduce((n, p) => n + p.reduce((m, r) => m + r.length, 0), 0);
}

export function bbox(g: ParcelGeometry): BBox {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  for (const p of polygons(g)) for (const r of p) for (const [x, y] of r) {
    w = Math.min(w, x); s = Math.min(s, y); e = Math.max(e, x); n = Math.max(n, y);
  }
  return [w, s, e, n];
}

const R = 6378137; // WGS 84 equatorial radius (m); spherical approximation, within ~0.5 % of PostGIS geodesic area
const rad = (d: number) => (d * Math.PI) / 180;

/** Signed spherical ring area in m² (positive = counter-clockwise). */
function ringAreaM2(r: Ring): number {
  let sum = 0;
  for (let i = 0; i < r.length - 1; i++) {
    const [x1, y1] = r[i]!;
    const [x2, y2] = r[i + 1]!;
    sum += rad(x2 - x1) * (2 + Math.sin(rad(y1)) + Math.sin(rad(y2)));
  }
  return (sum * R * R) / 2;
}

/** Approximate area in hectares: outer rings minus holes. */
export function approxAreaHa(g: ParcelGeometry): number {
  let m2 = 0;
  for (const [outer, ...holes] of polygons(g)) {
    if (!outer) continue;
    m2 += Math.abs(ringAreaM2(outer)) - holes.reduce((s, h) => s + Math.abs(ringAreaM2(h)), 0);
  }
  return m2 / 10000;
}

/** Area-weighted centroid of the outer rings (planar, adequate for parcel-sized shapes). */
export function approxCentroid(g: ParcelGeometry): { lon: number; lat: number } {
  let a = 0, cx = 0, cy = 0;
  for (const [outer] of polygons(g)) {
    if (!outer) continue;
    for (let i = 0; i < outer.length - 1; i++) {
      const [x1, y1] = outer[i]!;
      const [x2, y2] = outer[i + 1]!;
      const f = x1 * y2 - x2 * y1;
      a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f;
    }
  }
  if (Math.abs(a) < 1e-18) {
    const [w, s, e, n] = bbox(g);
    return { lon: (w + e) / 2, lat: (s + n) / 2 };
  }
  return { lon: cx / (3 * a), lat: cy / (3 * a) };
}

// ── preview validation (mirrors the API rules; the API decides) ──────────────────────────────────────────
function segmentsCross(a: Position, b: Position, c: Position, d: Position): boolean {
  const o = (p: Position, q: Position, r: Position) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
  const o1 = o(a, b, c), o2 = o(a, b, d), o3 = o(c, d, a), o4 = o(c, d, b);
  if (o1 !== o2 && o3 !== o4) return true;
  const on = (p: Position, q: Position, r: Position) =>
    Math.min(p[0], r[0]) <= q[0] && q[0] <= Math.max(p[0], r[0]) && Math.min(p[1], r[1]) <= q[1] && q[1] <= Math.max(p[1], r[1]);
  return (o1 === 0 && on(a, c, b)) || (o2 === 0 && on(a, d, b)) || (o3 === 0 && on(c, a, d)) || (o4 === 0 && on(c, b, d));
}

/** Where segments ab and cd meet (for collinear overlaps: the first shared end point). */
function crossingPoint(a: Position, b: Position, c: Position, d: Position): Position {
  const den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0]);
  if (den === 0) return [c, d, a, b].find((p) => segmentsCross(a, b, p, p) || segmentsCross(c, d, p, p)) ?? c;
  const t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den;
  return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])];
}

/** First self-intersection of a closed ring (the crossing point), or null. O(n²); skipped above 2,000 vertices (the API still checks). */
export function findSelfIntersection(r: Ring): Position | null {
  const n = r.length - 1;
  if (n < 4 || n > 2000) return null;
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      if (j === i + 1 || (i === 0 && j === n - 1)) continue; // adjacent edges share a vertex
      if (segmentsCross(r[i]!, r[i + 1]!, r[j]!, r[j + 1]!)) return crossingPoint(r[i]!, r[i + 1]!, r[j]!, r[j + 1]!);
    }
  }
  return null;
}

export interface GeometryReview { errors: string[]; warnings: string[]; areaHa: number; centroid: { lon: number; lat: number } }

export function reviewGeometry(g: ParcelGeometry): GeometryReview {
  const errors: string[] = [];
  const warnings: string[] = [];
  const parts = polygons(g);
  if (parts.length === 0 || parts.every((p) => p.length === 0)) errors.push('The boundary is empty.');
  parts.forEach((rings, pi) => rings.forEach((r, ri) => {
    const where = `${parts.length > 1 ? `Part ${pi + 1}, ` : ''}${ri === 0 ? 'outer ring' : `hole ${ri}`}`;
    if (r.length < 4) errors.push(`${where}: needs at least 3 distinct corners.`);
    const x = findSelfIntersection(r);
    if (x) errors.push(`${where}: the boundary crosses itself near ${formatCoord(x[0])} ${formatCoord(x[1])}.`);
  }));
  const count = vertexCount(g);
  if (count > LIMITS.maxVertices) errors.push(`${count} vertices; the API accepts at most ${LIMITS.maxVertices}.`);
  const [w, s, e, n] = bbox(g);
  if (e - w > LIMITS.maxSpanDegrees || n - s > LIMITS.maxSpanDegrees) errors.push('The boundary spans more than 1 degree; not a plausible farm parcel.');
  const areaHa = errors.length ? 0 : approxAreaHa(g);
  if (!errors.length && areaHa < LIMITS.minAreaHa) errors.push(`About ${areaHa.toFixed(4)} ha; the API requires at least ${LIMITS.minAreaHa} ha.`);
  if (!errors.length && areaHa > LIMITS.maxAreaHa) errors.push(`About ${areaHa.toFixed(1)} ha; the API accepts at most ${LIMITS.maxAreaHa} ha.`);
  return { errors, warnings, areaHa, centroid: approxCentroid(g) };
}
