/**
 * Test double for maplibre-gl (jsdom has no WebGL). Records what the app asks the map to do, so tests can assert
 * rendered GeoJSON, layer visibility, fit-to-bounds and that switching layers never re-creates the map.
 */
type Handler = (e: Record<string, unknown>) => void;

export interface FakeLayer { id: string; type: string; source?: string; layout?: Record<string, unknown> }

export class FakeMap {
  static instances: FakeMap[] = [];
  static reset() { FakeMap.instances = []; }

  options: Record<string, unknown>;
  layers: FakeLayer[] = [];
  sources = new Map<string, { spec: Record<string, unknown>; data: unknown }>();
  handlers: Array<{ type: string; layer?: string; fn: Handler }> = [];
  fitCalls: Array<{ bounds: [[number, number], [number, number]]; options: unknown }> = [];
  zoom = 4;
  removed = false;
  sprite: string | null = null;
  canvas = { style: { cursor: '' } };
  dragPan = { enable() {}, disable() {} };
  doubleClickZoom = { enabled: true, enable() { this.enabled = true; }, disable() { this.enabled = false; } };
  touchZoomRotate = { disableRotation() {} };
  /** Features returned by queryRenderedFeatures for the next click (set by tests). */
  nextHits: Array<{ layer: { id: string }; properties: Record<string, unknown> }> = [];

  constructor(options: Record<string, unknown>) {
    this.options = options;
    const style = options.style as { sources: Record<string, Record<string, unknown>>; layers: FakeLayer[] };
    for (const [id, spec] of Object.entries(style.sources)) this.sources.set(id, { spec, data: spec.data });
    this.layers = style.layers.map((l) => ({ ...l, layout: { ...(l.layout ?? {}) } }));
    FakeMap.instances.push(this);
    queueMicrotask(() => this.fire('load', {}));
  }

  on(type: string, a: string | Handler, b?: Handler) {
    if (typeof a === 'string') this.handlers.push({ type, layer: a, fn: b! });
    else this.handlers.push({ type, fn: a });
    return this;
  }
  off() { return this; }
  fire(type: string, e: Record<string, unknown>, layer?: string) {
    for (const h of this.handlers) if (h.type === type && h.layer === layer) h.fn({ preventDefault() {}, ...e });
  }
  /** Simulates a click at a lng/lat with optional handle hits. */
  click(lng: number, lat: number, hits: FakeMap['nextHits'] = []) {
    this.nextHits = hits;
    this.fire('click', { point: { x: 0, y: 0 }, lngLat: { lng, lat } });
  }
  dragVertex(props: Record<string, unknown>, lng: number, lat: number) {
    this.fire('mousedown', { features: [{ properties: props }], lngLat: { lng, lat } }, 'draft-vertices');
    this.fire('mousemove', { lngLat: { lng, lat } });
    this.fire('mouseup', {});
  }
  queryRenderedFeatures(_p: unknown, opts?: { layers?: string[] }) {
    return this.nextHits.filter((h) => !opts?.layers || opts.layers.includes(h.layer.id));
  }

  addSource(id: string, spec: Record<string, unknown>) { this.sources.set(id, { spec, data: spec.data }); }
  getSource(id: string) {
    const s = this.sources.get(id);
    return s ? { setData: (d: unknown) => { s.data = d; } } : undefined;
  }
  addLayer(layer: FakeLayer, beforeId?: string) {
    const l = { ...layer, layout: { ...(layer.layout ?? {}) } };
    const i = beforeId ? this.layers.findIndex((x) => x.id === beforeId) : -1;
    if (i >= 0) this.layers.splice(i, 0, l); else this.layers.push(l);
  }
  getLayer(id: string) { return this.layers.find((l) => l.id === id); }
  setLayoutProperty(id: string, k: string, v: unknown) { const l = this.getLayer(id); if (l) l.layout = { ...l.layout, [k]: v }; }
  paint = new Map<string, Record<string, unknown>>();
  setPaintProperty(id: string, k: string, v: unknown) {
    const existing = this.paint.get(id) ?? {};
    this.paint.set(id, { ...existing, [k]: v });
  }
  paintOf(id: string) { return this.paint.get(id) ?? {}; }
  visibility(id: string) { return this.getLayer(id)?.layout?.visibility ?? 'visible'; }
  setSprite(url: string) { this.sprite = url; }
  fitBounds(bounds: [[number, number], [number, number]], options: unknown) { this.fitCalls.push({ bounds, options }); }
  zoomIn() { this.zoom += 1; }
  zoomOut() { this.zoom -= 1; }
  getCanvas() { return this.canvas; }
  remove() { this.removed = true; }
  /** GeoJSON currently held by a source. */
  data(id: string) { return this.sources.get(id)?.data as { features: Array<{ geometry: { type: string; coordinates: unknown }; properties: Record<string, unknown> }> }; }
}

export const fakeMaplibreModule = { Map: FakeMap, default: { Map: FakeMap } };

/** Minimal OpenFreeMap-like style served to tests (one base fill, one road line, one label). */
export const FAKE_VECTOR_STYLE = {
  version: 8,
  sprite: 'https://tiles.test/sprite',
  sources: { openmaptiles: { type: 'vector', url: 'https://tiles.test/planet' } },
  layers: [
    { id: 'background', type: 'background' },
    { id: 'landcover', type: 'fill', source: 'openmaptiles', 'source-layer': 'landcover' },
    { id: 'road_minor', type: 'line', source: 'openmaptiles', 'source-layer': 'transportation' },
    { id: 'place_label', type: 'symbol', source: 'openmaptiles', 'source-layer': 'place' },
  ],
};
