import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import modelInfo from '../../test/fixtures/model_info.json';
import { API, completedAssessment, page, problem, renderApp, summaryOf } from '../../test/utils';

const SQUARE = 'POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025, 75.85 30.90))';

describe('parcel registration', () => {
  it('validates locally, sends the boundary unchanged and shows the stored parcel', async () => {
    const user = userEvent.setup();
    let body: Record<string, unknown> = {};
    renderApp('/parcels/new', { handlers: [http.post(`${API}/api/v1/parcels`, async ({ request }) => {
      body = await request.json() as Record<string, unknown>;
      return HttpResponse.json({ parcelId: body.parcelId, crs: 'EPSG:4326', boundaryWkt: body.boundaryWkt, centroid: { lon: 75.85, lat: 30.9 },
        geodesicAreaHa: 7.21, recordedAreaHa: 7.5, location: { stateName: 'Punjab', districtName: null, villageName: null }, soilType: null,
        createdAt: '2026-12-17T10:00:00Z', updatedAt: '2026-12-17T10:00:00Z' }, { status: 201 });
    })] });
    await user.click(await screen.findByRole('button', { name: 'Register parcel' }));
    expect(screen.getByText('Parcel ID is required.')).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Parcel ID/), 'SYN-TEST-0001');
    await user.type(screen.getByLabelText(/^Boundary \(WKT\)/), 'POLYGON((75.85 30.90, 75.853 30.90, 75.853 30.9025, 75.85 30.9025))');
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(screen.getByText(/not closed/)).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/^Boundary \(WKT\)/));
    await user.type(screen.getByLabelText(/^Boundary \(WKT\)/), `  ${SQUARE}`);
    await user.type(screen.getByLabelText(/^Recorded area/), '7.5');
    await user.type(screen.getByLabelText(/^State/), 'Punjab');
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(await screen.findByRole('heading', { name: 'Parcel registered' })).toBeInTheDocument();
    expect(body).toEqual({ parcelId: 'SYN-TEST-0001', boundaryWkt: SQUARE, recordedAreaHa: 7.5, stateName: 'Punjab' });
    expect(screen.getByText('7.21 ha')).toBeInTheDocument();
  });

  it('shows geometry errors returned by the API', async () => {
    const user = userEvent.setup();
    renderApp('/parcels/new', { handlers: [http.post(`${API}/api/v1/parcels`, () => problem(422, 'INVALID_GEOMETRY', 'Parcel boundary is invalid', ['Self-intersection at or near point 75.85 30.9']))] });
    await user.type(await screen.findByLabelText(/^Parcel ID/), 'SYN-TEST-0002');
    await user.type(screen.getByLabelText(/^Boundary \(WKT\)/), SQUARE);
    await user.click(screen.getByRole('button', { name: 'Register parcel' }));
    expect(await screen.findByText('The API rejected the parcel')).toBeInTheDocument();
    expect(screen.getByText(/Self-intersection/)).toBeInTheDocument();
  });
});

describe('audit viewer', () => {
  it('distinguishes legacy unauthenticated events and offers no edit or delete', async () => {
    const events = [
      { eventId: 'e1', eventType: 'ASSESSMENT_CREATED', entityType: 'ASSESSMENT', entityId: 'a1', actorId: 'sub-1', actorVerified: true, actorRoles: ['LOAN_OFFICER'], outcome: 'SUCCESS', requestId: 'req-1', details: { status: 'COMPLETED' }, occurredAt: '2026-12-17T10:00:00Z' },
      { eventId: 'e2', eventType: 'PARCEL_REGISTERED', entityType: 'PARCEL', entityId: 'p1', actorId: 'unauthenticated', actorVerified: false, actorRoles: [], outcome: null, requestId: null, details: {}, occurredAt: '2026-12-01T10:00:00Z' },
    ];
    let lastUrl = '';
    renderApp('/audit', { roles: ['ADMIN'], handlers: [http.get(`${API}/api/v1/audit-events`, ({ request }) => { lastUrl = request.url; return HttpResponse.json(page(events)); })] });
    expect(await screen.findByTestId('legacy-event')).toHaveTextContent('Legacy · unauthenticated');
    expect(screen.getByTestId('legacy-event')).toHaveTextContent('Not recorded');
    expect(screen.getByTestId('audit-event')).toHaveTextContent('req-1');
    expect(screen.queryByRole('button', { name: /delete|edit/i })).not.toBeInTheDocument();
    await userEvent.click(within(screen.getByTestId('audit-event')).getByRole('button', { name: 'Details' }));
    expect(screen.getByText(/"status": "COMPLETED"/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Outcome'), 'DENIED');
    await screen.findByTestId('legacy-event');
    expect(new URL(lastUrl).searchParams.get('outcome')).toBe('DENIED');
  });
});

describe('assessment history filters', () => {
  it('sends filters to the API and paginates', async () => {
    const urls: URL[] = [];
    renderApp('/assessments', { roles: ['CREDIT_MANAGER'], handlers: [http.get(`${API}/api/v1/assessments`, ({ request }) => {
      urls.push(new URL(request.url));
      return HttpResponse.json({ ...page([summaryOf(completedAssessment)], 45), totalPages: 3 });
    })] });
    expect(await screen.findByText('SYN-PB-LDH-000001')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Risk band'), 'High');
    await userEvent.click(screen.getByRole('button', { name: /next/i }));
    const last = urls[urls.length - 1]!;
    expect(last.searchParams.get('riskBand')).toBe('High');
    expect(last.searchParams.get('page')).toBe('1');
    expect(screen.queryByRole('link', { name: 'New assessment' })).not.toBeInTheDocument();
  });
});

describe('risk analyst and model screens', () => {
  it('analyses and compares two completed assessments', async () => {
    const other = { ...completedAssessment, assessmentId: '33333333-3333-4333-8333-333333333333', parcelId: 'SYN-PB-LDH-000002',
      risk: { ...completedAssessment.risk!, score: 40, band: 'High' as const } };
    renderApp('/analysis', { roles: ['RISK_ANALYST'], handlers: [
      http.get(`${API}/api/v1/assessments`, () => HttpResponse.json(page([summaryOf(completedAssessment), summaryOf(other)]))),
      http.get(`${API}/api/v1/assessments/:id`, ({ params }) => HttpResponse.json(params.id === other.assessmentId ? other : completedAssessment)),
    ] });
    const rows = await screen.findAllByRole('button', { name: 'Analyse' });
    await userEvent.click(rows[0]!);
    expect(await screen.findByText('SHAP explanation')).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole('button', { name: /compare/i })[1]!);
    expect(await screen.findByRole('heading', { name: 'Comparison' })).toBeInTheDocument();
    expect(screen.getByText('Mean crop vigour')).toBeInTheDocument();
  });

  it('shows model metrics and the synthetic-data warning', async () => {
    renderApp('/model', { roles: ['CREDIT_MANAGER'], handlers: [http.get(`${API}/api/v1/model-info`, () => HttpResponse.json(modelInfo))] });
    expect(await screen.findByText('Trained on synthetic data')).toBeInTheDocument();
    expect(screen.getByText('ROC AUC')).toBeInTheDocument();
    expect(screen.getByText(/Retraining, drift monitoring/i)).toBeInTheDocument();
  });

  it('reports model-info outages', async () => {
    renderApp('/model', { roles: ['RISK_ANALYST'], handlers: [http.get(`${API}/api/v1/model-info`, () => problem(502, 'MODEL_INFO_UNAVAILABLE', 'x'))] });
    expect(await screen.findByText(/Model information is currently unavailable/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});
