import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse, delay } from 'msw';
import { describe, expect, it } from 'vitest';
import type { ParcelResponse, Role } from '../../api/types';
import { FakeMap } from '../../test/fakeMaplibre';
import { API, problem, renderApp } from '../../test/utils';

// synthetic boundaries only
const SQUARE = 'POLYGON((75.85 30.9, 75.853 30.9, 75.853 30.9025, 75.85 30.9025, 75.85 30.9))';
const MULTI = 'MULTIPOLYGON(((75.85 30.9, 75.851 30.9, 75.851 30.901, 75.85 30.901, 75.85 30.9)), ((75.86 30.9, 75.861 30.9, 75.861 30.901, 75.86 30.9)))';
const BOWTIE = 'POLYGON((75.85 30.9, 75.851 30.901, 75.851 30.9, 75.85 30.901, 75.85 30.9))';

const stored = (over: Partial<ParcelResponse> = {}): ParcelResponse => ({
  parcelId: 'SYN-PB-LDH-000002', crs: 'EPSG:4326',
  boundaryWkt: 'MULTIPOLYGON(((75.7132095 30.9714986,75.7143434 30.9724871,75.7139185 30.9728454,75.7127846 30.9718569,75.7132095 30.9714986)))',
  centroid: { lon: 75.713564, lat: 30.972172 }, geodesicAreaHa: 0.8752, recordedAreaHa: 0.878,
  location: { stateName: 'Punjab', districtName: 'Ludhiana', villageName: 'Harihalli' }, soilType: 'ALLUVIAL',
  createdAt: '2026-12-17T10:00:00Z', updatedAt: '2026-12-17T10:00:00Z', ...over,
});

async function mapReady(): Promise<FakeMap> {
  await waitFor(() => expect(screen.getByTestId('parcel-map')).toHaveAttribute('data-status', 'ready'));
  return FakeMap.instances[FakeMap.instances.length - 1]!;
}
const shapeOf = (m: FakeMap) => m.data('parcel').features.map((f) => f.geometry);
const boundaryBox = () => screen.getByLabelText(/^Boundary \(WKT\)/) as HTMLTextAreaElement;
const panel = () => within(screen.getByRole('complementary', { name: 'Parcel information' }));

function open(path = '/parcels/new', roles: Role[] = ['LOAN_OFFICER'], handlers: Parameters<typeof renderApp>[1] extends infer O ? O extends { handlers?: infer H } ? H : never : never = []) {
  return renderApp(path, { roles, handlers });
}

describe('GIS parcel map: coordinates input', () => {
  it('renders a valid POLYGON, fits the map to it and shows browser-estimated measurements', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    expect(screen.getByText(/Paste WKT coordinates or draw on the map/)).toBeInTheDocument(); // map empty state
    expect(panel().getByRole('status', { name: /No boundary yet/ })).toBeInTheDocument();
    await user.click(boundaryBox());
    await user.paste(SQUARE);
    await waitFor(() => expect(shapeOf(map)).toHaveLength(1));
    expect(shapeOf(map)[0]).toEqual({ type: 'Polygon', coordinates: [[[75.85, 30.9], [75.853, 30.9], [75.853, 30.9025], [75.85, 30.9025], [75.85, 30.9]]] });
    expect(map.fitCalls.at(-1)!.bounds).toEqual([[75.85, 30.9], [75.853, 30.9025]]);
    expect(panel().getByText('Polygon · 5 vertices')).toBeInTheDocument();
    expect(panel().getByText(/≈ 7\.97\d* ha/)).toBeInTheDocument();
    expect(panel().getByText('Area (browser estimate)')).toBeInTheDocument();
    expect(panel().getByRole('status', { name: /Passes browser checks/ })).toBeInTheDocument();
    expect(boundaryBox().value).toBe(SQUARE);                                    // typed text is never rewritten
  });

  it('renders a MULTIPOLYGON with both parts', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await user.click(boundaryBox());
    await user.paste(MULTI);
    await waitFor(() => expect(shapeOf(map)[0]?.type).toBe('MultiPolygon'));
    expect((shapeOf(map)[0]!.coordinates as unknown[]).length).toBe(2);
    expect(panel().getByText('MultiPolygon · 9 vertices')).toBeInTheDocument();
  });

  it('shows invalid WKT and self-intersection clearly and draws nothing for unparseable text', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await user.click(boundaryBox());
    await user.paste('POLYGON((75.85 30.9, 75.853 30.9, 75.853 30.9025))');
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(screen.getByText(/at least 4 points/)).toBeInTheDocument();
    expect(shapeOf(map)).toHaveLength(0);
    expect(panel().getByRole('status', { name: /Boundary has problems/ })).toBeInTheDocument();
    await user.clear(boundaryBox());
    await user.paste(BOWTIE);
    await waitFor(() => expect(panel().getByText(/crosses itself/)).toBeInTheDocument());
    expect(shapeOf(map)).toHaveLength(1);                                         // drawn so the officer can see the problem
    // the outline comes from the rings as lines, so a zero-net-area bow-tie still shows (the tiler drops such polygons)
    const rings = map.data('parcel-rings').features[0]!.geometry;
    expect(rings.type).toBe('MultiLineString');
    expect((rings.coordinates as unknown[][])[0]).toHaveLength(5);
    expect(map.getLayer('parcel-outline')?.source).toBe('parcel-rings');
  });
});

describe('GIS parcel map: drawing and editing', () => {
  async function drawSquare(user: ReturnType<typeof userEvent.setup>, map: FakeMap) {
    await user.click(screen.getByRole('radio', { name: 'Draw on map' }));
    await user.click(screen.getByRole('button', { name: 'Start drawing' }));
    act(() => { map.click(75.85, 30.9); map.click(75.853, 30.9); map.click(75.853, 30.9025); map.click(75.85, 30.9025); });
    await waitFor(() => expect(map.data('draft-vertices').features).toHaveLength(4));
    expect(map.doubleClickZoom.enabled).toBe(false);                             // double-click finishes instead of zooming
    // clicking the first corner closes the shape
    act(() => map.click(75.85, 30.9, [{ layer: { id: 'draft-vertices' }, properties: { part: -1, ring: 0, index: 0 } }]));
    await waitFor(() => expect(boundaryBox().value).toBe(SQUARE));
  }

  it('draws a polygon on the map and fills in the WKT', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await drawSquare(user, map);
    expect(shapeOf(map)[0]!.type).toBe('Polygon');
    expect(map.doubleClickZoom.enabled).toBe(true);
    expect(panel().getByText('Polygon · 5 vertices')).toBeInTheDocument();
  });

  it('edits vertices: drag to move, mid-point to insert, select and delete', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await drawSquare(user, map);
    act(() => map.dragVertex({ part: 0, ring: 0, index: 2 }, 75.854, 30.903));
    await waitFor(() => expect(boundaryBox().value).toBe('POLYGON((75.85 30.9, 75.853 30.9, 75.854 30.903, 75.85 30.9025, 75.85 30.9))'));
    act(() => map.click(75.8515, 30.899, [{ layer: { id: 'draft-midpoints' }, properties: { part: 0, ring: 0, index: 0 } }]));
    await waitFor(() => expect(boundaryBox().value).toContain('75.8515 30.899'));
    expect(map.data('draft-vertices').features.find((f) => f.properties.selected)?.properties.index).toBe(1);
    await user.click(screen.getByRole('button', { name: 'Delete corner' }));
    await waitFor(() => expect(boundaryBox().value).not.toContain('75.8515 30.899'));
    // keyboard: select a corner and press Delete; a triangle cannot lose more corners
    act(() => map.click(75.85, 30.9025, [{ layer: { id: 'draft-vertices' }, properties: { part: 0, ring: 0, index: 3 } }]));
    screen.getByTestId('parcel-map').focus();
    await user.keyboard('{Delete}');
    await waitFor(() => expect(map.data('draft-vertices').features).toHaveLength(3));
    act(() => map.click(75.85, 30.9, [{ layer: { id: 'draft-vertices' }, properties: { part: 0, ring: 0, index: 0 } }]));
    await user.click(screen.getByRole('button', { name: 'Delete corner' }));
    expect(screen.getByRole('alert')).toHaveTextContent(/at least 3 corners/);
  });

  it('clears the polygon and starts again', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await drawSquare(user, map);
    await user.click(screen.getByRole('button', { name: 'Clear and redraw' }));
    expect(boundaryBox().value).toBe('');
    expect(shapeOf(map)).toHaveLength(0);
    expect(map.data('draft-vertices').features).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Start drawing' })).toBeInTheDocument();
  });

  it('deletes one part of a MultiPolygon via the selected corner', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await user.click(boundaryBox());
    await user.paste(MULTI);
    await user.click(screen.getByRole('radio', { name: 'Draw on map' }));
    expect(screen.getByRole('button', { name: 'Delete part' })).toBeDisabled();
    act(() => map.click(75.86, 30.9, [{ layer: { id: 'draft-vertices' }, properties: { part: 1, ring: 0, index: 0 } }]));
    await user.click(screen.getByRole('button', { name: 'Delete part' }));
    await waitFor(() => expect(boundaryBox().value).toBe('POLYGON((75.85 30.9, 75.851 30.9, 75.851 30.901, 75.85 30.901, 75.85 30.9))'));
    expect(screen.queryByRole('button', { name: 'Delete part' })).toBeNull();
  });
});

describe('GIS parcel map: layers and controls', () => {
  it('switches Street, Satellite, Terrain and Hybrid without re-creating the map or touching the parcel', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await user.click(boundaryBox());
    await user.paste(SQUARE);
    await waitFor(() => expect(map.getLayer('landcover')).toBeDefined());       // vector street layers added
    await waitFor(() => expect(map.visibility('landcover')).toBe('visible'));
    const before = JSON.stringify(map.data('parcel'));
    const layer = (name: string) => user.click(screen.getByRole('radio', { name }));

    await layer('Satellite');
    expect(map.visibility('kshetrapal-satellite')).toBe('visible');
    expect(map.visibility('landcover')).toBe('none');
    expect(map.visibility('place_label')).toBe('none');
    expect(screen.getByTestId('map-attribution')).toHaveTextContent(/Sentinel-2 cloudless 2024 by EOX/);

    await layer('Hybrid');
    expect(map.visibility('kshetrapal-satellite')).toBe('visible');
    expect(map.visibility('road_minor')).toBe('visible');
    expect(map.visibility('place_label')).toBe('visible');
    expect(map.visibility('landcover')).toBe('none');

    await layer('Terrain');
    expect(map.visibility('kshetrapal-terrain')).toBe('visible');
    expect(map.visibility('kshetrapal-satellite')).toBe('none');
    expect(screen.getByTestId('map-attribution')).toHaveTextContent(/OpenTopoMap/);

    await layer('Street');
    expect(map.visibility('landcover')).toBe('visible');
    expect(map.visibility('kshetrapal-terrain')).toBe('none');

    expect(FakeMap.instances).toHaveLength(1);                                    // never re-initialised
    expect(JSON.stringify(map.data('parcel'))).toBe(before);
    expect(map.layers.map((l) => l.id).slice(-7)).toEqual(['parcel-fill', 'parcel-halo', 'parcel-outline', 'parcel-extrusion', 'draft-path', 'draft-midpoints', 'draft-vertices']);
    expect(map.visibility('parcel-extrusion')).toBe('none');                       // 3D overlay stays hidden until the user toggles it
    expect(panel().getByText('Street')).toBeInTheDocument();
  });

  it('fit-to-parcel and zoom controls drive the map', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    expect(screen.getByRole('button', { name: 'Fit to parcel' })).toBeDisabled();
    await user.click(boundaryBox());
    await user.paste(SQUARE);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Fit to parcel' })).toBeEnabled());
    const n = map.fitCalls.length;
    await user.click(screen.getByRole('button', { name: 'Fit to parcel' }));
    expect(map.fitCalls).toHaveLength(n + 1);
    expect(map.fitCalls.at(-1)).toEqual({ bounds: [[75.85, 30.9], [75.853, 30.9025]], options: { padding: 56, maxZoom: 18, duration: 0 } });
    await user.click(screen.getByRole('button', { name: 'Zoom in' }));
    await user.click(screen.getByRole('button', { name: 'Zoom in' }));
    await user.click(screen.getByRole('button', { name: 'Zoom out' }));
    expect(map.zoom).toBe(5);
  });

  it('keeps working when satellite tiles fail', async () => {
    const user = userEvent.setup();
    open();
    const map = await mapReady();
    await user.click(boundaryBox());
    await user.paste(SQUARE);
    await user.click(screen.getByRole('radio', { name: 'Satellite' }));
    act(() => map.fire('error', { sourceId: 'kshetrapal-satellite' }));
    expect(await screen.findByText(/Satellite tiles could not be loaded/)).toBeInTheDocument();
    expect(shapeOf(map)).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Register parcel' })).toBeEnabled();
  });

  it('removes the map instance when leaving the page', async () => {
    const { router } = open();
    const map = await mapReady();
    await act(() => router.navigate('/'));
    expect(map.removed).toBe(true);
  });
});

describe('GIS parcel map: backend integration', () => {
  it('registers a drawn boundary through POST /api/v1/parcels exactly once and shows the API values', async () => {
    const user = userEvent.setup();
    const bodies: Array<Record<string, unknown>> = [];
    open('/parcels/new', ['LOAN_OFFICER'], [http.post(`${API}/api/v1/parcels`, async ({ request }) => {
      const body = await request.json() as Record<string, unknown>;
      bodies.push(body);
      await delay(150);
      return HttpResponse.json(stored({ parcelId: body.parcelId as string, boundaryWkt: `MULTIPOLYGON((${(body.boundaryWkt as string).slice(8, -1)}))`,
        geodesicAreaHa: 7.9494, recordedAreaHa: null, centroid: { lon: 75.8515, lat: 30.90125 }, location: { stateName: null, districtName: null, villageName: null } }), { status: 201 });
    })]);
    const map = await mapReady();
    await user.type(screen.getByLabelText(/^Parcel ID/), 'SYN-GIS-0001');
    await user.click(screen.getByRole('radio', { name: 'Draw on map' }));
    await user.click(screen.getByRole('button', { name: 'Start drawing' }));
    act(() => { map.click(75.85, 30.9); map.click(75.853, 30.9); map.click(75.853, 30.9025); map.click(75.85, 30.9025); });
    await user.click(screen.getByRole('button', { name: 'Finish shape' }));
    const submit = screen.getByRole('button', { name: 'Register parcel' });
    await user.dblClick(submit);                                                     // double submit
    expect(await screen.findByRole('heading', { name: 'Parcel registered' })).toBeInTheDocument();
    expect(bodies).toHaveLength(1);
    expect(bodies[0]).toEqual({ parcelId: 'SYN-GIS-0001', boundaryWkt: SQUARE });
    expect(panel().getByText('7.9494 ha')).toBeInTheDocument();                     // authoritative API area, not the estimate
    expect(panel().getByText('Area (computed by API)')).toBeInTheDocument();
    expect(panel().getByRole('status', { name: /Validated and stored by the API/ })).toBeInTheDocument();
    expect(shapeOf(map)[0]!.type).toBe('MultiPolygon');                             // the stored geometry is shown
    expect(map.data('draft-vertices').features).toHaveLength(0);                    // no longer editable
  });

  it('shows the API geometry rejection and a duplicate-ID conflict', async () => {
    const user = userEvent.setup();
    let status = 422;
    open('/parcels/new', ['LOAN_OFFICER'], [http.post(`${API}/api/v1/parcels`, () => status === 422
      ? problem(422, 'INVALID_GEOMETRY', 'Parcel boundary is invalid', ['Invalid polygon geometry: Self-intersection near (75.850500 30.900500)'])
      : problem(409, 'PARCEL_ALREADY_EXISTS', 'A parcel with this ID is already registered'))]);
    await mapReady();
    await user.type(screen.getByLabelText(/^Parcel ID/), 'SYN-GIS-0002');
    await user.click(boundaryBox());
    await user.paste(SQUARE);
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(await screen.findByText('The API rejected the parcel')).toBeInTheDocument();
    expect(screen.getByText(/Self-intersection near/)).toBeInTheDocument();
    expect(panel().getByRole('status', { name: /Rejected by the API/ })).toBeInTheDocument();
    status = 409;
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(await screen.findByText('A parcel with this ID already exists')).toBeInTheDocument();
  });

  it('shows a stored parcel read-only and only reuses its boundary as a NEW registration', async () => {
    const user = userEvent.setup();
    open('/parcels/new', ['ADMIN'], [http.get(`${API}/api/v1/parcels/:id`, () => HttpResponse.json(stored()))]);
    const map = await mapReady();
    await user.click(screen.getByRole('tab', { name: /Find parcel/ }));
    expect(screen.getByText(/Find a parcel by ID/)).toBeInTheDocument();
    await user.type(screen.getByLabelText('Parcel ID'), 'SYN-PB-LDH-000002');
    await user.click(screen.getByRole('button', { name: 'Find' }));
    await waitFor(() => expect(shapeOf(map)).toHaveLength(1));
    expect(map.data('draft-vertices').features).toHaveLength(0);                    // read-only: no edit handles
    expect(panel().getByText('Harihalli')).toBeInTheDocument();
    expect(panel().getByText('0.8752 ha')).toBeInTheDocument();
    expect(panel().getByText(/\+0\.0028 ha|−0\.0028 ha/)).toBeInTheDocument();       // difference vs declared 0.878
    expect(panel().getByRole('status', { name: /Validated and stored by the API/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Use as new boundary' }));
    expect((screen.getByLabelText(/^Parcel ID/) as HTMLInputElement).value).toBe(''); // must choose a new ID
    expect(boundaryBox().value).toBe(stored().boundaryWkt);
    expect(map.data('draft-vertices').features.length).toBeGreaterThan(0);
  });
});

describe('GIS parcel map: access and layout', () => {
  it.each([['CREDIT_MANAGER', '/parcels/new'], ['RISK_ANALYST', '/parcels/new'], ['LOAN_OFFICER', '/parcels'], ['CREDIT_MANAGER', '/parcels']] as const)(
    '%s cannot open %s and no map is created', async (role, path) => {
      open(path, [role]);
      expect(await screen.findByText('This screen is not available for your role')).toBeInTheDocument();
      expect(screen.queryByTestId('parcel-map')).toBeNull();
    });

  it('roles that may only view parcels get a read-only map on the parcel record', async () => {
    open('/parcels/SYN-PB-LDH-000002', ['RISK_ANALYST'], [http.get(`${API}/api/v1/parcels/:id`, () => HttpResponse.json(stored()))]);
    const map = await mapReady();
    await waitFor(() => expect(shapeOf(map)).toHaveLength(1));
    expect(screen.queryByRole('button', { name: 'Start drawing' })).toBeNull();
    expect(screen.queryByRole('tab', { name: /New boundary/ })).toBeNull();
    expect(screen.getByRole('radio', { name: 'Satellite' })).toHaveAttribute('aria-checked', 'true');
  });

  it('officers open the registration workspace on the New boundary tab', async () => {
    open('/parcels/new', ['LOAN_OFFICER']);
    await mapReady();
    expect(screen.getByRole('tab', { name: /New boundary/ })).toHaveAttribute('aria-selected', 'true');
  });

  it('uses the responsive three-column layout: map first and full-width on tablet, centred on desktop', async () => {
    open();
    await mapReady();
    const grid = screen.getByRole('region', { name: 'Parcel tools' }).parentElement!;
    expect(grid.className).toMatch(/md:grid-cols-2/);
    expect(grid.className).toMatch(/xl:grid-cols-\[21rem_minmax\(0,1fr\)_19rem\]/);
    const mapCell = screen.getByTestId('parcel-map').closest('.order-first')!;
    expect(mapCell.className).toMatch(/md:col-span-2/);
    expect(mapCell.className).toMatch(/xl:order-none/);
  });
});
