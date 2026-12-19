import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { AssessmentSummary } from '../../api/types';
import { API, page, renderApp } from '../../test/utils';

const ITEMS: AssessmentSummary[] = [
  {
    assessmentId: 'a-1',
    applicationId: 'app-1',
    parcelId: 'FARM-000001',
    status: 'COMPLETED',
    errorCode: null,
    risk: { probability: 0.12, score: 12, band: 'Low', modelVersion: 'v1' },
    usesSyntheticData: false,
    hasOfficerDecision: true,
    createdAt: '2026-12-18T10:00:00Z',
  },
  {
    assessmentId: 'a-0',
    applicationId: 'app-0',
    parcelId: 'FARM-000001',
    status: 'COMPLETED',
    errorCode: null,
    risk: { probability: 0.45, score: 45, band: 'High', modelVersion: 'v1' },
    usesSyntheticData: false,
    hasOfficerDecision: true,
    createdAt: '2026-12-10T10:00:00Z',
  },
  {
    assessmentId: 'a-2',
    applicationId: 'app-2',
    parcelId: 'SYN-PB-000002',
    status: 'COMPLETED',
    errorCode: null,
    risk: { probability: 0.62, score: 62, band: 'High', modelVersion: 'v1' },
    usesSyntheticData: true,
    hasOfficerDecision: false,
    createdAt: '2026-12-19T08:00:00Z',
  },
];

describe('ParcelManagementPage', () => {
  it('lists deduplicated parcels and filters by search, risk band, and decision status', async () => {
    const user = userEvent.setup();
    renderApp('/parcels', {
      roles: ['ADMIN'],
      handlers: [http.get(`${API}/api/v1/assessments`, () => HttpResponse.json(page(ITEMS, ITEMS.length)))],
    });

    expect(await screen.findByRole('link', { name: 'Add new farm' }, { timeout: 5000 })).toBeInTheDocument();
    const table = await screen.findByRole('table');
    expect(within(table).getByRole('link', { name: 'FARM-000001' })).toBeInTheDocument();
    expect(within(table).getByRole('link', { name: 'SYN-PB-000002' })).toBeInTheDocument();
    // FARM-000001 has 2 assessments, latest is Low (12 / 100)
    const farm1Row = within(table).getByRole('link', { name: 'FARM-000001' }).closest('tr')!;
    expect(within(farm1Row).getByText('2')).toBeInTheDocument();
    expect(within(farm1Row).getByText('12 / 100')).toBeInTheDocument();

    // Filter by risk band = High
    await user.selectOptions(screen.getByLabelText('Latest risk band'), 'High');
    expect(screen.queryByRole('link', { name: 'FARM-000001' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'SYN-PB-000002' })).toBeInTheDocument();

    // Filter by decision = Decided (with High still selected -> empty)
    await user.selectOptions(screen.getByLabelText('Decision status'), 'DECIDED');
    expect(screen.getByText('No parcels match these filters')).toBeInTheDocument();

    // Clear filters -> both return, then search by Parcel ID
    await user.click(screen.getAllByRole('button', { name: /Clear filters/i })[0]!);
    await user.type(screen.getByLabelText('Search Parcel ID'), 'SYN-PB');
    expect(screen.queryByRole('link', { name: 'FARM-000001' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'SYN-PB-000002' })).toBeInTheDocument();
  });
});
