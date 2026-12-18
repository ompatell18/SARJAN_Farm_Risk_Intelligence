import { describe, expect, it } from 'vitest';
import { drawGeometry, drawReducer, EMPTY_DRAW, type DrawState } from './drawing';
import { approxAreaHa, approxCentroid, bbox, findSelfIntersection, formatCoord, parseWkt, reviewGeometry, toWkt, type ParcelGeometry } from './geo';

// synthetic boundaries only (Phase 2 pilot style, Ludhiana)
const SYN_000002 = 'POLYGON((75.7132095 30.9714986, 75.7143434 30.9724871, 75.7139185 30.9728454, 75.7127846 30.9718569, 75.7132095 30.9714986))';
const SQUARE = 'POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025, 75.85 30.90))';
const MULTI = 'MULTIPOLYGON(((75.85 30.90, 75.851 30.90, 75.851 30.901, 75.85 30.901, 75.85 30.90)), ((75.86 30.90, 75.861 30.90, 75.861 30.901, 75.86 30.90)))';
const WITH_HOLE = 'POLYGON((75.85 30.90, 75.86 30.90, 75.86 30.91, 75.85 30.91, 75.85 30.90), (75.852 30.902, 75.854 30.902, 75.854 30.904, 75.852 30.902))';
// geodesic areas measured with PostGIS ST_Area(geography) on the local stack (2026-12-18)
const PG_SQUARE = 7.9494;
const PG_SYN_000002 = 0.8752;
const BOWTIE = 'POLYGON((75.85 30.90, 75.851 30.901, 75.851 30.90, 75.85 30.901, 75.85 30.90))';

describe('WKT → GeoJSON', () => {
  it('parses a valid POLYGON into GeoJSON with longitude first', () => {
    const r = parseWkt(SYN_000002);
    expect(r.ok).toBe(true);
    expect(r.geometry?.type).toBe('Polygon');
    expect((r.geometry as { coordinates: number[][][] }).coordinates[0]![0]).toEqual([75.7132095, 30.9714986]);
    expect((r.geometry as { coordinates: number[][][] }).coordinates[0]).toHaveLength(5);
  });

  it('parses MULTIPOLYGON parts and polygon holes', () => {
    const m = parseWkt(MULTI);
    expect(m.geometry?.type).toBe('MultiPolygon');
    expect((m.geometry as { coordinates: unknown[] }).coordinates).toHaveLength(2);
    const h = parseWkt(WITH_HOLE);
    expect((h.geometry as { coordinates: unknown[] }).coordinates).toHaveLength(2); // outer + hole
  });

  it('accepts lowercase, extra whitespace and line breaks', () => {
    expect(parseWkt('  polygon (( 75.85 30.90 ,75.853 30.90,\n 75.853 30.9025, 75.85 30.90 ))').ok).toBe(true);
  });

  it.each([
    ['', /Enter the parcel boundary/],
    ['LINESTRING(75.85 30.90, 75.86 30.91)', /POLYGON/],
    ['POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025))', /not closed/],
    ['POLYGON((75.85 30.90, 75.86 30.91, 75.85 30.90))', /at least 4 points/],
    ['POLYGON((75.85 abc, 75.853 30.90, 75.853 30.9025, 75.85 abc))', /longitude latitude/],
    ['POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.90)', /unbalanced parentheses/],
    ['POLYGON((200 30.90, 201 30.90, 201 31, 200 30.90))', /outside longitude/],
  ])('rejects invalid WKT %#', (text, msg) => {
    const r = parseWkt(text);
    expect(r.ok).toBe(false);
    expect(r.geometry).toBeNull();
    expect(r.errors.join(' ')).toMatch(msg);
  });

  it('warns (and changes nothing) when coordinates look like latitude longitude', () => {
    const r = parseWkt('POLYGON((30.90 75.85, 30.90 75.853, 30.9025 75.853, 30.90 75.85))');
    expect(r.warnings.join(' ')).toMatch(/latitude longitude/);
  });
});

describe('GeoJSON → WKT', () => {
  it('round-trips polygons and multipolygons with up to 7 decimals', () => {
    for (const w of [SYN_000002, MULTI, WITH_HOLE]) {
      const g = parseWkt(w).geometry!;
      expect(parseWkt(toWkt(g)).geometry).toEqual(g);
    }
    expect(toWkt(parseWkt(SQUARE).geometry!)).toBe('POLYGON((75.85 30.9, 75.853 30.9, 75.853 30.9025, 75.85 30.9025, 75.85 30.9))');
    expect(formatCoord(75.123456789)).toBe('75.1234568');
  });
});

describe('preview measurements', () => {
  it('estimates the area within 1 % of the PostGIS geodesic area', () => {
    const syn = approxAreaHa(parseWkt(SYN_000002).geometry!);
    expect(Math.abs(syn - PG_SYN_000002) / PG_SYN_000002).toBeLessThan(0.01);
    const sq = approxAreaHa(parseWkt(SQUARE).geometry!);
    expect(Math.abs(sq - PG_SQUARE) / PG_SQUARE).toBeLessThan(0.01);
  });

  it('subtracts holes and adds multipolygon parts', () => {
    const outerOnly = approxAreaHa(parseWkt('POLYGON((75.85 30.90, 75.86 30.90, 75.86 30.91, 75.85 30.91, 75.85 30.90))').geometry!);
    expect(approxAreaHa(parseWkt(WITH_HOLE).geometry!)).toBeLessThan(outerOnly);
  });

  it('computes the bbox and a centroid inside the parcel', () => {
    const g = parseWkt(SQUARE).geometry!;
    expect(bbox(g)).toEqual([75.85, 30.9, 75.853, 30.9025]);
    const c = approxCentroid(g);
    expect(c.lon).toBeCloseTo(75.8515, 5);
    expect(c.lat).toBeCloseTo(30.90125, 5);
  });

  it('detects self-intersection (bow-tie) and passes a simple ring', () => {
    const bow = parseWkt(BOWTIE).geometry as { coordinates: [number, number][][] };
    const x = findSelfIntersection(bow.coordinates[0]!)!;
    expect(x[0]).toBeCloseTo(75.8505, 9);                                          // the crossing itself, not a corner
    expect(x[1]).toBeCloseTo(30.9005, 9);
    const sq = parseWkt(SQUARE).geometry as { coordinates: [number, number][][] };
    expect(findSelfIntersection(sq.coordinates[0]!)).toBeNull();
  });

  it('applies the API limits as a preview: self-intersection, area and span', () => {
    expect(reviewGeometry(parseWkt(BOWTIE).geometry!).errors.join(' ')).toMatch(/crosses itself/);
    expect(reviewGeometry(parseWkt('POLYGON((75.85 30.90, 75.8501 30.90, 75.8501 30.9001, 75.85 30.90))').geometry!).errors.join(' ')).toMatch(/at least 0.01 ha/);
    expect(reviewGeometry(parseWkt('POLYGON((75.0 30.0, 76.5 30.0, 76.5 30.5, 75.0 30.0))').geometry!).errors.join(' ')).toMatch(/more than 1 degree/);
    expect(reviewGeometry(parseWkt('POLYGON((75.80 30.90, 75.82 30.90, 75.82 30.92, 75.80 30.92, 75.80 30.90))').geometry!).errors.join(' ')).toMatch(/at most 100 ha/);
    const ok = reviewGeometry(parseWkt(SYN_000002).geometry!);
    expect(ok.errors).toEqual([]);
  });
});

describe('drawing reducer', () => {
  const corners: Array<[number, number]> = [[75.85, 30.9], [75.853, 30.9], [75.853, 30.9025], [75.85, 30.9025]];
  const drawn = (): DrawState => {
    let s = drawReducer(EMPTY_DRAW, { type: 'start' });
    for (const c of corners) s = drawReducer(s, { type: 'add', at: c });
    return drawReducer(s, { type: 'finish' });
  };

  it('draws a polygon: start, add corners, finish closes the ring', () => {
    const s = drawn();
    expect(s.active).toBeNull();
    const g = drawGeometry(s) as { type: string; coordinates: number[][][] };
    expect(g.type).toBe('Polygon');
    expect(g.coordinates[0]).toEqual([...corners, corners[0]]);
  });

  it('refuses to finish with fewer than 3 corners and supports undo/cancel', () => {
    let s = drawReducer(drawReducer(EMPTY_DRAW, { type: 'start' }), { type: 'add', at: corners[0]! });
    s = drawReducer(s, { type: 'add', at: corners[0]! });           // duplicate click ignored
    expect(s.active).toHaveLength(1);
    s = drawReducer(s, { type: 'finish' });
    expect(s.notice).toMatch(/at least 3 corners/);
    s = drawReducer(drawReducer(s, { type: 'add', at: corners[1]! }), { type: 'undo' });
    expect(s.active).toHaveLength(1);
    expect(drawReducer(s, { type: 'cancel' }).active).toBeNull();
  });

  it('moves a vertex, keeping the ring closed when the first corner moves', () => {
    const s = drawReducer(drawn(), { type: 'move', ref: { part: 0, ring: 0, index: 0 }, at: [75.849, 30.899] });
    const ring = (drawGeometry(s) as { coordinates: number[][][] }).coordinates[0]!;
    expect(ring[0]).toEqual([75.849, 30.899]);
    expect(ring[ring.length - 1]).toEqual([75.849, 30.899]);
  });

  it('inserts a vertex after a corner and deletes a selected vertex, never below 3 corners', () => {
    let s = drawReducer(drawn(), { type: 'insert', ref: { part: 0, ring: 0, index: 0 }, at: [75.8515, 30.8995] });
    expect((drawGeometry(s) as { coordinates: number[][][] }).coordinates[0]).toHaveLength(6);
    expect(s.selected).toEqual({ part: 0, ring: 0, index: 1 });
    s = drawReducer(s, { type: 'delete' });
    s = drawReducer(s, { type: 'delete', ref: { part: 0, ring: 0, index: 3 } });
    expect((drawGeometry(s) as { coordinates: number[][][] }).coordinates[0]).toHaveLength(4); // 3 corners + closing
    s = drawReducer(s, { type: 'delete', ref: { part: 0, ring: 0, index: 0 } });
    expect(s.notice).toMatch(/at least 3 corners/);
    expect(drawReducer(s, { type: 'delete' }).notice).toMatch(/Select a corner/);
  });

  it('adds a second part (MultiPolygon), deletes a part, clears and loads', () => {
    let s = drawReducer(drawn(), { type: 'start' });
    for (const [x, y] of corners) s = drawReducer(s, { type: 'add', at: [x + 0.01, y] });
    s = drawReducer(s, { type: 'finish' });
    expect(drawGeometry(s)?.type).toBe('MultiPolygon');
    expect(drawGeometry(drawReducer(s, { type: 'deletePart', part: 1 }))?.type).toBe('Polygon');
    expect(drawGeometry(drawReducer(s, { type: 'clear' }))).toBeNull();
    const loaded = drawReducer(EMPTY_DRAW, { type: 'load', geometry: parseWkt(MULTI).geometry as ParcelGeometry });
    expect(loaded.parts).toHaveLength(2);
  });
});
