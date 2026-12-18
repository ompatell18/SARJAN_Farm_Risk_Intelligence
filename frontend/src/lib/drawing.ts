/**
 * Boundary drawing and vertex editing as a pure reducer. The map component only renders this state and turns
 * clicks/drags into actions, so every editing rule is unit-testable without WebGL.
 */
import { polygons, type ParcelGeometry, type Position, type Ring } from './geo';

export interface VertexRef { part: number; ring: number; index: number }

export interface DrawState {
  /** Finished polygons: rings are closed (first position repeated last). */
  parts: Ring[][];
  /** Open path while the user is placing the corners of a new part; null when not drawing. */
  active: Position[] | null;
  selected: VertexRef | null;
  /** Last refused action, shown to the user (e.g. "a ring needs 3 corners"). */
  notice: string | null;
}

export type DrawAction =
  | { type: 'start' }
  | { type: 'add'; at: Position }
  | { type: 'undo' }
  | { type: 'finish' }
  | { type: 'cancel' }
  | { type: 'select'; ref: VertexRef | null }
  | { type: 'move'; ref: VertexRef; at: Position }
  | { type: 'insert'; ref: VertexRef; at: Position }        // insert after ref.index
  | { type: 'delete'; ref?: VertexRef }                      // defaults to the selected vertex
  | { type: 'deletePart'; part: number }
  | { type: 'load'; geometry: ParcelGeometry | null }
  | { type: 'clear' };

export const EMPTY_DRAW: DrawState = { parts: [], active: null, selected: null, notice: null };

const copyRing = (r: Ring): Ring => r.map((p) => [p[0], p[1]] as Position);
const open = (r: Ring): Position[] => r.slice(0, -1);
const close = (pts: Position[]): Ring => [...pts, [pts[0]![0], pts[0]![1]]];
const same = (a: Position, b: Position) => a[0] === b[0] && a[1] === b[1];

function updateRing(s: DrawState, ref: VertexRef, f: (pts: Position[]) => Position[] | string): DrawState {
  const ring = s.parts[ref.part]?.[ref.ring];
  if (!ring) return s;
  const next = f(open(ring));
  if (typeof next === 'string') return { ...s, notice: next };
  const parts = s.parts.map((p, pi) => (pi !== ref.part ? p : p.map((r, ri) => (ri !== ref.ring ? r : close(next)))));
  return { ...s, parts, notice: null };
}

export function drawReducer(s: DrawState, a: DrawAction): DrawState {
  switch (a.type) {
    case 'start':
      return { ...s, active: [], selected: null, notice: null };
    case 'add': {
      if (!s.active) return s;
      const last = s.active[s.active.length - 1];
      if (last && same(last, a.at)) return s;                               // double-click adds the same point twice
      return { ...s, active: [...s.active, a.at], notice: null };
    }
    case 'undo':
      return s.active ? { ...s, active: s.active.slice(0, -1), notice: null } : s;
    case 'finish':
      if (!s.active) return s;
      if (s.active.length < 3) return { ...s, notice: 'Place at least 3 corners before finishing the shape.' };
      return { ...s, parts: [...s.parts, [close(s.active)]], active: null, notice: null };
    case 'cancel':
      return { ...s, active: null, notice: null };
    case 'select':
      return { ...s, selected: a.ref, notice: null };
    case 'move':
      return updateRing(s, a.ref, (pts) => pts.map((p, i) => (i === a.ref.index ? a.at : p)));
    case 'insert': {
      const next = updateRing(s, a.ref, (pts) => [...pts.slice(0, a.ref.index + 1), a.at, ...pts.slice(a.ref.index + 1)]);
      return { ...next, selected: { ...a.ref, index: a.ref.index + 1 } };
    }
    case 'delete': {
      const ref = a.ref ?? s.selected;
      if (!ref) return { ...s, notice: 'Select a corner first (click it on the map).' };
      const next = updateRing(s, ref, (pts) => (pts.length <= 3 ? 'A ring needs at least 3 corners. Delete the whole shape instead.'
        : pts.filter((_, i) => i !== ref.index)));
      return next.notice ? next : { ...next, selected: null };
    }
    case 'deletePart':
      return { ...s, parts: s.parts.filter((_, i) => i !== a.part), selected: null, notice: null };
    case 'load':
      return { parts: a.geometry ? polygons(a.geometry).map((p) => p.map(copyRing)) : [], active: null, selected: null, notice: null };
    case 'clear':
      return EMPTY_DRAW;
  }
}

/** The finished shape as GeoJSON: null, a Polygon (one part) or a MultiPolygon. */
export function drawGeometry(s: DrawState): ParcelGeometry | null {
  if (s.parts.length === 0) return null;
  return s.parts.length === 1 ? { type: 'Polygon', coordinates: s.parts[0]! } : { type: 'MultiPolygon', coordinates: s.parts };
}
