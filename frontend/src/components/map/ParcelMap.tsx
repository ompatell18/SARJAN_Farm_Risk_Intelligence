import { Layers, LocateFixed, Minus, Mountain, Plus } from 'lucide-react';
import type { GeoJSONSource, LayerSpecification, Map as MlMap, MapLayerMouseEvent, MapMouseEvent, MapTouchEvent, SourceSpecification,
  StyleSpecification } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import type { DrawAction, DrawState, VertexRef } from '../../lib/drawing';
import { bbox, polygons, type ParcelGeometry, type Position } from '../../lib/geo';
import { cx } from '../ui/cx';
import { BASEMAPS, MAP_SOURCES, basemap, type BasemapId } from './basemaps';

/**
 * Interactive parcel map (MapLibre GL JS). The map instance is created once per mount and removed on unmount;
 * switching basemaps only toggles layer visibility (no style reload, no re-created map, the parcel layers are
 * untouched). Tile failures never block the page: the parcel stays drawn on a plain background.
 */
export interface ParcelMapProps {
  /** Shape drawn with fill and highlighted outline (stored parcel or the current draft). */
  geometry: ParcelGeometry | null;
  basemap: BasemapId;
  onBasemapChange: (id: BasemapId) => void;
  /** Editing state and dispatcher. Omit both for a read-only map. */
  draw?: DrawState;
  onDraw?: (a: DrawAction) => void;
  /** Change this value to fit the map to `geometry` (e.g. after loading or pasting a boundary). */
  fitKey?: string | number;
  className?: string;
  emptyMessage?: string;
  /**
   * Optional override of the parcel polygon's fill (choropleth colour). When omitted the map uses its
   * default green fill. The outline colour stays constant so the parcel shape is always readable regardless
   * of the chosen indicator.
   */
  fillColor?: string;
  fillOpacity?: number;
}

const INDIA_CENTER: [number, number] = [78.9, 22.6];
const SAT = 'kshetrapal-satellite';
const TERRAIN = 'kshetrapal-terrain';
const DEM = 'kshetrapal-dem';
const PARCEL_3D_LAYER = 'parcel-extrusion';
const PARCEL_LAYERS = ['parcel-fill', 'parcel-halo', 'parcel-outline'] as const;
const EMPTY_FC = { type: 'FeatureCollection' as const, features: [] };
/** Metres of synthetic height given to the parcel extrusion so it reads as a volume on terrain. */
const PARCEL_EXTRUSION_HEIGHT_M = 8;
/** Vertical exaggeration for the DEM; 1.5 makes Indian terrain legible without feeling cartoonish. */
const TERRAIN_EXAGGERATION = 1.5;
/** Default pitch applied when the user first turns 3D on. */
const DEFAULT_3D_PITCH = 55;

type GeoJSONSourceData = Parameters<GeoJSONSource['setData']>[0];
type TileIssue = 'street' | 'satellite' | 'terrain';
interface Feature { type: 'Feature'; properties: Record<string, unknown>; geometry: { type: string; coordinates: unknown } }

function baseStyle(): StyleSpecification {
  return {
    version: 8,
    glyphs: MAP_SOURCES.glyphs,
    sources: {
      [SAT]: { type: 'raster', tiles: [MAP_SOURCES.satelliteTiles], tileSize: 256, maxzoom: MAP_SOURCES.satelliteMaxZoom,
        attribution: basemap('satellite').attribution },
      [TERRAIN]: { type: 'raster', tiles: [...MAP_SOURCES.terrainTiles], tileSize: 256, maxzoom: MAP_SOURCES.terrainMaxZoom,
        attribution: basemap('terrain').attribution },
      // DEM used only by the 3D toggle (`setTerrain`); it is a data source, never drawn as a basemap.
      [DEM]: { type: 'raster-dem', tiles: [MAP_SOURCES.demTiles], tileSize: 256, maxzoom: MAP_SOURCES.demMaxZoom,
        encoding: 'terrarium', attribution: MAP_SOURCES.demAttribution },
      parcel: { type: 'geojson', data: EMPTY_FC },
      // outline drawn from the rings as lines: the GeoJSON tiler drops polygon rings whose signed area is ~0
      // (e.g. a symmetric bow-tie), and a self-intersecting boundary must stay visible so it can be corrected
      'parcel-rings': { type: 'geojson', data: EMPTY_FC },
      'draft-path': { type: 'geojson', data: EMPTY_FC },
      'draft-vertices': { type: 'geojson', data: EMPTY_FC },
      'draft-midpoints': { type: 'geojson', data: EMPTY_FC },
    },
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': '#eef0ea' } },
      { id: SAT, type: 'raster', source: SAT, layout: { visibility: 'none' } },
      { id: TERRAIN, type: 'raster', source: TERRAIN, layout: { visibility: 'none' } },
      { id: 'parcel-fill', type: 'fill', source: 'parcel', paint: { 'fill-color': '#2f7d4a', 'fill-opacity': 0.18 } },
      { id: 'parcel-halo', type: 'line', source: 'parcel-rings', paint: { 'line-color': '#ffffff', 'line-width': 5, 'line-opacity': 0.85 } },
      { id: 'parcel-outline', type: 'line', source: 'parcel-rings', paint: { 'line-color': '#d97706', 'line-width': 2.5 } },
      // 3D parcel block — hidden until the user toggles the 3D view. Works with every basemap because it is
      // a transparent overlay driven by the same `parcel` source.
      { id: PARCEL_3D_LAYER, type: 'fill-extrusion', source: 'parcel', layout: { visibility: 'none' },
        paint: { 'fill-extrusion-color': '#2f7d4a', 'fill-extrusion-base': 0,
          'fill-extrusion-height': PARCEL_EXTRUSION_HEIGHT_M, 'fill-extrusion-opacity': 0.55 } },
      // The atmospheric sky was a dedicated layer in MapLibre GL v2 and became a top-level `map.setSky(...)`
      // call in v3+ (which this project uses). It is enabled only inside the 3D toggle effect below.
      { id: 'draft-path', type: 'line', source: 'draft-path', paint: { 'line-color': '#d97706', 'line-width': 2, 'line-dasharray': [2, 1.5] } },
      { id: 'draft-midpoints', type: 'circle', source: 'draft-midpoints',
        paint: { 'circle-radius': 4, 'circle-color': '#ffffff', 'circle-opacity': 0.9, 'circle-stroke-color': '#d97706', 'circle-stroke-width': 1 } },
      { id: 'draft-vertices', type: 'circle', source: 'draft-vertices',
        paint: { 'circle-radius': 6, 'circle-color': ['case', ['get', 'selected'], '#a4262c', '#ffffff'], 'circle-stroke-color': '#d97706', 'circle-stroke-width': 2.5 } },
    ],
  };
}

/** Vector (OpenFreeMap) layers: "overlay" = roads, boundaries and labels (also shown on Hybrid); "base" = the rest. */
function classify(layer: LayerSpecification): 'base' | 'overlay' | 'skip' {
  if (layer.type === 'background') return 'skip';
  const sourceLayer = 'source-layer' in layer ? layer['source-layer'] : undefined;
  if (layer.type === 'symbol' || (layer.type === 'line' && (sourceLayer === 'transportation' || sourceLayer === 'boundary'))) return 'overlay';
  return 'base';
}

function editHandles(draw: DrawState | undefined) {
  const vertices: Feature[] = [];
  const midpoints: Feature[] = [];
  const paths: Feature[] = [];
  if (!draw) return { vertices, midpoints, paths };
  const sel = draw.selected;
  draw.parts.forEach((rings, part) => rings.forEach((r, ring) => {
    const pts = r.slice(0, -1);
    pts.forEach((p, index) => {
      vertices.push({ type: 'Feature', properties: { part, ring, index, selected: !!sel && sel.part === part && sel.ring === ring && sel.index === index },
        geometry: { type: 'Point', coordinates: p } });
      const q = pts[(index + 1) % pts.length]!;
      midpoints.push({ type: 'Feature', properties: { part, ring, index }, geometry: { type: 'Point', coordinates: [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2] } });
    });
  }));
  if (draw.active) {
    draw.active.forEach((p, index) => vertices.push({ type: 'Feature', properties: { part: -1, ring: 0, index, selected: false }, geometry: { type: 'Point', coordinates: p } }));
    if (draw.active.length > 1) paths.push({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: draw.active } });
  }
  return { vertices, midpoints, paths };
}

const featureCollection = (features: Feature[]) => ({ type: 'FeatureCollection' as const, features }) as unknown as GeoJSONSourceData;

export function ParcelMap({ geometry, basemap: mode, onBasemapChange, draw, onDraw, fitKey, className,
  emptyMessage, fillColor, fillOpacity }: ParcelMapProps) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MlMap | null>(null);
  const layerIds = useRef<{ base: string[]; overlay: string[] }>({ base: [], overlay: [] });
  const latest = useRef({ geometry, draw, onDraw, mode });
  latest.current = { geometry, draw, onDraw, mode };
  const [status, setStatus] = useState<'loading' | 'ready' | 'unavailable'>('loading');
  const [issues, setIssues] = useState<TileIssue[]>([]);
  /** 3D view is off by default. It works with every basemap because terrain, sky and the extruded parcel are
   * overlays on top of whichever basemap is currently visible. */
  const [threeD, setThreeD] = useState(false);
  /** Guards the 3D effect against running on first mount. Skips the effect entirely in environments (tests)
   * whose MapLibre double lacks setTerrain/dragRotate/easeTo. Once the user turns 3D on, the guard is retired. */
  const threeDTouched = useRef(false);
  const editable = !!draw && !!onDraw;

  // create the map once
  useEffect(() => {
    let cancelled = false;
    let map: MlMap | null = null;
    const report = (i: TileIssue) => setIssues((cur) => (cur.includes(i) ? cur : [...cur, i]));

    import('./mapEngine').then(({ default: ml }) => {
      if (cancelled || !container.current) return;
      try {
        map = new ml.Map({ container: container.current, style: baseStyle(), center: INDIA_CENTER, zoom: 4, maxZoom: 19,
          attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false, touchPitch: false });
      } catch {
        setStatus('unavailable');                    // e.g. no WebGL: boundary entry and registration still work
        return;
      }
      mapRef.current = map;
      map.touchZoomRotate.disableRotation();
      map.on('error', (ev) => {
        const e = ev as unknown as { sourceId?: string };
        if (e.sourceId === SAT) report('satellite');
        else if (e.sourceId === TERRAIN) report('terrain');
        else if (e.sourceId === 'openmaptiles' || e.sourceId === 'ne2_shaded') report('street');
      });
      map.on('load', () => {
        if (cancelled || !map) return;
        wireEditing(map);
        setStatus('ready');
        void addVectorLayers(map).catch(() => report('street'));
      });
    }).catch(() => setStatus('unavailable'));

    async function addVectorLayers(m: MlMap) {
      const res = await fetch(MAP_SOURCES.vectorStyle);
      if (!res.ok) throw new Error(`vector style HTTP ${res.status}`);
      const style = (await res.json()) as StyleSpecification;
      if (cancelled || mapRef.current !== m) return;
      if (typeof style.sprite === 'string') m.setSprite(style.sprite);
      for (const [id, src] of Object.entries(style.sources)) if (!m.getSource(id)) m.addSource(id, src as SourceSpecification);
      const ids = { base: [] as string[], overlay: [] as string[] };
      for (const layer of style.layers) {
        const kind = classify(layer);
        if (kind === 'skip') continue;
        m.addLayer({ ...layer, layout: { ...(layer as { layout?: object }).layout, visibility: 'none' } } as LayerSpecification,
          kind === 'base' ? SAT : PARCEL_LAYERS[0]);
        ids[kind].push(layer.id);
      }
      layerIds.current = ids;
      applyBasemap(m, latest.current.mode);
    }

    function wireEditing(m: MlMap) {
      const canvas = m.getCanvas();
      let dragging: VertexRef | null = null;
      const refOf = (f: { properties?: Record<string, unknown> | null }): VertexRef =>
        ({ part: Number(f.properties?.part), ring: Number(f.properties?.ring), index: Number(f.properties?.index) });
      const dispatch = (a: DrawAction) => latest.current.onDraw?.(a);

      m.on('click', (e: MapMouseEvent) => {
        const { draw: d } = latest.current;
        if (!d || !latest.current.onDraw) return;
        const hits = m.queryRenderedFeatures(e.point, { layers: ['draft-vertices', 'draft-midpoints'] });
        const vertex = hits.find((h) => h.layer.id === 'draft-vertices');
        const mid = hits.find((h) => h.layer.id === 'draft-midpoints');
        if (d.active) {
          const r = vertex ? refOf(vertex) : null;
          if (r && r.part === -1 && r.index === 0 && d.active.length >= 3) dispatch({ type: 'finish' });
          else dispatch({ type: 'add', at: [e.lngLat.lng, e.lngLat.lat] });
          return;
        }
        if (vertex) dispatch({ type: 'select', ref: refOf(vertex) });
        else if (mid) dispatch({ type: 'insert', ref: refOf(mid), at: [e.lngLat.lng, e.lngLat.lat] });
        else if (d.selected) dispatch({ type: 'select', ref: null });
      });
      m.on('dblclick', (e: MapMouseEvent) => {
        if (latest.current.draw?.active) { e.preventDefault(); dispatch({ type: 'finish' }); }
      });

      const startDrag = (e: MapLayerMouseEvent | MapTouchEvent, f: { properties?: Record<string, unknown> | null } | undefined) => {
        const d = latest.current.draw;
        if (!d || d.active || !f) return;
        const r = refOf(f);
        if (r.part < 0) return;
        e.preventDefault();
        dragging = r;
        dispatch({ type: 'select', ref: r });
        canvas.style.cursor = 'grabbing';
      };
      const moveDrag = (e: MapMouseEvent | MapTouchEvent) => {
        if (!dragging) return;
        dispatch({ type: 'move', ref: dragging, at: [e.lngLat.lng, e.lngLat.lat] as Position });
      };
      const endDrag = () => { if (dragging) { dragging = null; canvas.style.cursor = ''; } };
      m.on('mousedown', 'draft-vertices', (e: MapLayerMouseEvent) => startDrag(e, e.features?.[0]));
      m.on('touchstart', 'draft-vertices', (e: MapTouchEvent & { features?: Array<{ properties?: Record<string, unknown> | null }> }) => startDrag(e, e.features?.[0]));
      m.on('mousemove', moveDrag);
      m.on('touchmove', moveDrag);
      m.on('mouseup', endDrag);
      m.on('touchend', endDrag);
      m.on('mouseenter', 'draft-vertices', () => { if (!dragging) canvas.style.cursor = 'pointer'; });
      m.on('mouseleave', 'draft-vertices', () => { if (!dragging) canvas.style.cursor = latest.current.draw?.active ? 'crosshair' : ''; });
    }

    return () => {
      cancelled = true;
      map?.remove();                                   // removes WebGL context, DOM and every map listener
      mapRef.current = null;
    };
  }, []);

  // basemap switch: visibility only
  useEffect(() => { if (status === 'ready' && mapRef.current) applyBasemap(mapRef.current, mode); }, [mode, status]);

  // 3D toggle — terrain, sky, parcel extrusion and camera pitch are all driven by a single boolean so turning
  // 3D off always returns the map to its flat initial state, regardless of the chosen basemap.
  useEffect(() => {
    if (!threeD && !threeDTouched.current) return;                  // never engaged: do nothing (keeps tests green)
    threeDTouched.current = true;
    const m = mapRef.current;
    if (status !== 'ready' || !m) return;
    // Every call below is wrapped so a non-conforming test double (or a runtime where terrain fails to load,
    // e.g. no connectivity to AWS Open Data) never crashes the map. 3D is purely a visual enhancement.
    const run = (fn: () => void) => { try { fn(); } catch { /* 3D is best-effort */ } };
    if (threeD) {
      run(() => m.setTerrain({ source: DEM, exaggeration: TERRAIN_EXAGGERATION }));
      run(() => m.setSky({
        'sky-color': '#9fc5ff', 'horizon-color': '#dfeeff', 'fog-color': '#f6f7f4',
        'sky-horizon-blend': 0.6, 'horizon-fog-blend': 0.5, 'fog-ground-blend': 0.5,
      }));
      if (m.getLayer(PARCEL_3D_LAYER)) m.setLayoutProperty(PARCEL_3D_LAYER, 'visibility', 'visible');
      run(() => m.dragRotate.enable());
      run(() => (m as unknown as { touchPitch?: { enable: () => void } }).touchPitch?.enable());
      run(() => m.touchZoomRotate.enable());
      run(() => m.easeTo({ pitch: DEFAULT_3D_PITCH, duration: 600 }));
    } else {
      run(() => m.setTerrain(null));
      run(() => m.setSky({}));                                      // clear atmosphere; invisible at pitch 0 anyway
      if (m.getLayer(PARCEL_3D_LAYER)) m.setLayoutProperty(PARCEL_3D_LAYER, 'visibility', 'none');
      run(() => m.easeTo({ pitch: 0, bearing: 0, duration: 600 }));
      run(() => m.dragRotate.disable());
      run(() => (m as unknown as { touchPitch?: { disable: () => void } }).touchPitch?.disable());
      run(() => m.touchZoomRotate.disableRotation());
    }
  }, [threeD, status]);

  // parcel choropleth: the farm-health map changes the fill colour per indicator without recreating the map.
  // Only runs when a caller actually overrides the fill, so ParcelWorkspace (which passes neither) stays a no-op.
  useEffect(() => {
    if (fillColor === undefined && fillOpacity === undefined) return;
    const m = mapRef.current;
    if (status !== 'ready' || !m || !m.getLayer('parcel-fill')) return;
    m.setPaintProperty('parcel-fill', 'fill-color', fillColor ?? '#2f7d4a');
    m.setPaintProperty('parcel-fill', 'fill-opacity', fillOpacity ?? 0.18);
  }, [fillColor, fillOpacity, status]);

  function applyBasemap(m: MlMap, id: BasemapId) {
    const vis = (ids: readonly string[], on: boolean) => ids.forEach((l) => { if (m.getLayer(l)) m.setLayoutProperty(l, 'visibility', on ? 'visible' : 'none'); });
    vis(layerIds.current.base, id === 'street');
    vis(layerIds.current.overlay, id === 'street' || id === 'hybrid');
    vis([SAT], id === 'satellite' || id === 'hybrid');
    vis([TERRAIN], id === 'terrain');
  }

  // data: parcel shape + editing handles
  useEffect(() => {
    const m = mapRef.current;
    if (status !== 'ready' || !m) return;
    const shape: Feature[] = geometry ? [{ type: 'Feature', properties: {}, geometry }] : [];
    const h = editHandles(editable ? draw : undefined);
    (m.getSource('parcel') as GeoJSONSource | undefined)?.setData(featureCollection(shape));
    const rings: Feature[] = geometry ? [{ type: 'Feature', properties: {}, geometry: { type: 'MultiLineString', coordinates: polygons(geometry).flat() } }] : [];
    (m.getSource('parcel-rings') as GeoJSONSource | undefined)?.setData(featureCollection(rings));
    (m.getSource('draft-vertices') as GeoJSONSource | undefined)?.setData(featureCollection(h.vertices));
    (m.getSource('draft-midpoints') as GeoJSONSource | undefined)?.setData(featureCollection(h.midpoints));
    (m.getSource('draft-path') as GeoJSONSource | undefined)?.setData(featureCollection(h.paths));
    const drawing = !!draw?.active;
    m.getCanvas().style.cursor = drawing ? 'crosshair' : '';
    if (drawing) m.doubleClickZoom.disable(); else m.doubleClickZoom.enable();
  }, [geometry, draw, editable, status]);

  // fit to the parcel when asked
  useEffect(() => { if (status === 'ready') fit(); }, [fitKey, status]); // eslint-disable-line react-hooks/exhaustive-deps

  function fit() {
    const m = mapRef.current;
    const g = latest.current.geometry;
    if (!m || !g || polygons(g).length === 0) return;
    const [w, s, e, n] = bbox(g);
    m.fitBounds([[w, s], [e, n]], { padding: 56, maxZoom: 18, duration: 0 });
  }

  function onKeyDown(e: KeyboardEvent) {
    if (!editable) return;
    if ((e.key === 'Delete' || e.key === 'Backspace') && draw?.selected) { e.preventDefault(); onDraw?.({ type: 'delete' }); }
    else if (e.key === 'Escape' && draw?.active) onDraw?.({ type: 'cancel' });
    else if (e.key === 'Enter' && draw?.active) onDraw?.({ type: 'finish' });
  }

  const current = basemap(mode);
  const hasContent = !!geometry || !!draw?.active?.length;
  const issue = issues.find((i) => (i === 'street' && mode === 'street') || (i === 'satellite' && (mode === 'satellite' || mode === 'hybrid')) || (i === 'terrain' && mode === 'terrain'));

  return (
    <div className={cx('flex min-h-0 flex-col overflow-hidden rounded-xl border border-line bg-panel shadow-sm', className)}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3 py-2">
        <div role="radiogroup" aria-label="Map layer" className="inline-flex rounded-lg border border-line-strong bg-surface p-0.5">
          {BASEMAPS.map((b) => (
            <button key={b.id} type="button" role="radio" aria-checked={mode === b.id} onClick={() => onBasemapChange(b.id)} title={b.source}
              className={cx('rounded-md px-3 py-1 text-xs font-medium', mode === b.id ? 'bg-brand-700 text-white shadow-sm' : 'text-ink-soft hover:bg-brand-50')}>
              {b.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setThreeD((v) => !v)}
            aria-pressed={threeD}
            aria-label={threeD ? 'Switch to 2D view' : 'Switch to 3D view (terrain, sky and extruded parcel)'}
            title={threeD ? 'Switch to 2D view' : 'Switch to 3D view'}
            data-testid="map-3d-toggle"
            className={cx('inline-flex h-8 items-center gap-1 rounded-md border px-2 text-xs font-semibold transition-colors',
              threeD ? 'border-brand-700 bg-brand-700 text-white hover:bg-brand-800'
                : 'border-line-strong bg-panel text-ink-soft hover:bg-brand-50')}
          >
            <Mountain className="size-4" aria-hidden />
            <span>3D</span>
          </button>
          <MapButton label="Zoom in" onClick={() => mapRef.current?.zoomIn({ duration: 200 })}><Plus className="size-4" /></MapButton>
          <MapButton label="Zoom out" onClick={() => mapRef.current?.zoomOut({ duration: 200 })}><Minus className="size-4" /></MapButton>
          <MapButton label="Fit to parcel" onClick={fit} disabled={!geometry}><LocateFixed className="size-4" /></MapButton>
        </div>
      </div>
      <div className="relative min-h-[22rem] flex-1">
        {/* maplibre-gl.css gives the map container `position: relative` (unlayered CSS beats Tailwind utilities),
            so the absolute positioning lives on a wrapper and the container just fills it */}
        <div className="absolute inset-0">
          <div ref={container} className="h-full w-full" role="region" aria-label={`Parcel map, ${current.label} layer`} tabIndex={0} onKeyDown={onKeyDown}
            data-testid="parcel-map" data-basemap={mode} data-status={status} />
        </div>
        {status === 'loading' && <div className="pointer-events-none absolute inset-0 grid place-items-center text-sm text-ink-muted">Loading map…</div>}
        {status === 'unavailable' && (
          <div className="absolute inset-0 grid place-items-center p-6 text-center text-sm text-ink-soft">
            The interactive map is unavailable in this browser (WebGL could not start). Boundary entry by coordinates and registration still work.
          </div>
        )}
        {status === 'ready' && !hasContent && emptyMessage !== '' && (
          <div className="pointer-events-none absolute inset-x-0 top-1/2 mx-auto w-fit max-w-sm -translate-y-1/2 rounded-lg bg-panel/90 px-4 py-3 text-center text-sm text-ink-soft shadow">
            <Layers className="mx-auto mb-1 size-5 text-brand-600" aria-hidden />
            {emptyMessage ?? 'No parcel selected.'}
          </div>
        )}
        {issue && (
          <div role="status" className="absolute left-3 top-3 max-w-xs rounded-md bg-risk-medium-bg px-3 py-2 text-xs text-risk-medium shadow">
            {current.label} tiles could not be loaded. The parcel boundary is unaffected; try another layer.
          </div>
        )}
      </div>
      <p className="border-t border-line px-3 py-1.5 text-[11px] leading-snug text-ink-muted" data-testid="map-attribution">
        <span className="font-medium text-ink-soft">{current.label}:</span> {current.source}. {current.attribution}
        {threeD && <span className="block text-ink-muted">3D view · {MAP_SOURCES.demAttribution}</span>}
        {current.note && <span className="block text-ink-muted">{current.note}</span>}
      </p>
    </div>
  );
}

function MapButton({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} disabled={disabled}
      className="grid size-8 place-items-center rounded-md border border-line-strong bg-panel text-ink-soft hover:bg-brand-50 disabled:opacity-40">
      {children}
    </button>
  );
}
