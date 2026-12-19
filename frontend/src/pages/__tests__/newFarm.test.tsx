import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { ParcelResponse } from '../../api/types';
import { FakeMap } from '../../test/fakeMaplibre';
import { API, completedAssessment, renderApp } from '../../test/utils';

const storedParcel: ParcelResponse = {
  parcelId: 'FARM-000001',
  crs: 'EPSG:4326',
  boundaryWkt: 'POLYGON ((75.85 30.9, 75.853 30.9, 75.853 30.9025, 75.85 30.9025, 75.85 30.9))',
  centroid: { lon: 75.8515, lat: 30.90125 },
  geodesicAreaHa: 7.95,
  recordedAreaHa: 7.95,
  location: { stateName: 'Punjab', districtName: 'Ludhiana', villageName: 'Harihalli' },
  soilType: 'ALLUVIAL',
  createdAt: '2026-12-17T10:00:00Z',
  updatedAt: '2026-12-17T10:00:00Z',
};

async function mapReady(): Promise<FakeMap> {
  await waitFor(() => expect(screen.getByTestId('parcel-map')).toHaveAttribute('data-status', 'ready'));
  return FakeMap.instances[FakeMap.instances.length - 1]!;
}

describe('NewFarmPage workflow', () => {
  it('places FarmSummary at the top as a sticky breadcrumb, splits Stage 2 into 2a and 2b, and hides the 59-feature table behind Advanced / Analyst view', async () => {
    const user = userEvent.setup();
    renderApp('/parcels/new-farm', {
      roles: ['LOAN_OFFICER'],
      handlers: [
        http.post(`${API}/api/v1/parcels`, () => HttpResponse.json(storedParcel, { status: 201 })),
        http.post(`${API}/api/v1/assessments`, () =>
          HttpResponse.json(completedAssessment, { status: 201 }),
        ),
        http.get('https://nominatim.openstreetmap.org/*', () => HttpResponse.json({ address: {} })),
        http.get('https://archive-api.open-meteo.com/*', () => HttpResponse.json({})),
        http.get('https://modis.ornl.gov/*', () => HttpResponse.json({})),
        http.post('https://overpass-api.de/*', () => HttpResponse.json({ elements: [] })),
        http.post('https://overpass.kumi.systems/*', () => HttpResponse.json({ elements: [] })),
      ],
    });

    // 1. FarmSummary is at the top as a sticky breadcrumb before StageProgress.
    const summary = await screen.findByRole('region', { name: 'Farm summary' }, { timeout: 5000 });
    expect(summary.className).toContain('sticky');
    expect(summary.className).toContain('top-16');

    const progress = screen.getByRole('list', { name: 'Farm registration progress' });
    expect(summary.compareDocumentPosition(progress) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    // Progress shows Stage 2a and Stage 2b.
    expect(within(progress).getByText('Stage 2a')).toBeInTheDocument();
    expect(within(progress).getByText('Stage 2b')).toBeInTheDocument();

    // Stage 1: Draw a polygon on the map and advance to Stage 2a.
    const map = await mapReady();
    await user.click(screen.getByRole('button', { name: 'Start drawing' }));
    act(() => {
      map.click(75.85, 30.9);
      map.click(75.853, 30.9);
      map.click(75.853, 30.9025);
      map.click(75.85, 30.9025);
    });
    await waitFor(() => expect(map.data('draft-vertices').features).toHaveLength(4));
    await user.click(screen.getByRole('button', { name: 'Finish shape' }));
    await user.click(screen.getByRole('button', { name: /Continue to farm details/i }));

    // Stage 2a: Farm details only (6 fields, no loan amount field yet).
    expect(await screen.findByRole('heading', { name: /Stage 2a · Farm details/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/Parcel \/ application ID/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Soil type/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Loan amount/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Continue to loan terms/i }));

    // Stage 2b: Loan terms only (6 fields, no parcel ID field).
    expect(await screen.findByRole('heading', { name: /Stage 2b · Loan terms/i })).toBeInTheDocument();
    expect(screen.queryByLabelText(/Parcel \/ application ID/i)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Loan amount \(INR\)/i), '120000');
    await user.type(screen.getByLabelText(/Scale of finance \(INR per ha\)/i), '60000');

    await user.click(screen.getByRole('button', { name: /Register & start assessment/i }));

    // Stage 3: Live agricultural indicators.
    expect(await screen.findByRole('heading', { name: /Stage 3 · Live agricultural indicator analysis/i })).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: /Continue to AI risk assessment/i }));

    // Stage 4: Gauge, band, and top 3 SHAP factors visible; 59-feature table hidden behind toggle.
    expect(await screen.findByRole('heading', { name: /Stage 4 · AI risk assessment/i })).toBeInTheDocument();
    expect(screen.getByText('Top 3 SHAP factors')).toBeInTheDocument();
    expect(screen.queryByTestId('analyst-view')).not.toBeInTheDocument();

    const analystToggle = screen.getByRole('button', { name: /Advanced \/ Analyst view/i });
    expect(analystToggle).toHaveAttribute('aria-expanded', 'false');
    await user.click(analystToggle);

    expect(analystToggle).toHaveAttribute('aria-expanded', 'true');
    expect(await screen.findByTestId('analyst-view')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Model inputs/i })).toBeInTheDocument();
  });
});
