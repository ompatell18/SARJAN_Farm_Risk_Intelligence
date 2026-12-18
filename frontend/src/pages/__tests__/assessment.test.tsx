import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import modelInfo from '../../test/fixtures/model_info.json';
import { API, completedAssessment, failedAssessment, partialAssessment, problem, renderApp, undecidedCompleted } from '../../test/utils';

const parcel = {
  parcelId: 'SYN-PB-LDH-000001', crs: 'EPSG:4326', boundaryWkt: 'POLYGON((75.85 30.9, 75.853 30.9, 75.853 30.9025, 75.85 30.9025, 75.85 30.9))',
  centroid: { lon: 75.8515, lat: 30.90125 }, geodesicAreaHa: 8.0123, recordedAreaHa: 8, location: { stateName: 'Punjab', districtName: 'Ludhiana', villageName: null },
  soilType: 'ALLUVIAL', createdAt: '2026-12-17T10:00:00Z', updatedAt: '2026-12-17T10:00:00Z',
};
const parcelHandler = http.get(`${API}/api/v1/parcels/:id`, ({ params }) =>
  params.id === parcel.parcelId ? HttpResponse.json(parcel) : problem(404, 'PARCEL_NOT_FOUND', 'Parcel not found'));

async function fillWizard(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText('Parcel ID'), parcel.parcelId);
  await user.click(screen.getByRole('button', { name: 'Find' }));
  expect(await screen.findByText('Ludhiana', { exact: false })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /continue/i }));
  await user.click(screen.getByRole('button', { name: /review/i }));
  expect(screen.getByText('Loan amount is required.')).toBeInTheDocument();
  await user.type(screen.getByLabelText(/Loan amount/), '150000');
  await user.type(screen.getByLabelText(/Loan-to-scale-of-finance ratio/), '0.85');
  await user.selectOptions(screen.getByLabelText(/Financed crop/), 'WHEAT');
  await user.click(screen.getByRole('button', { name: /review/i }));
  expect(await screen.findByText('3. Review before submitting')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /submit assessment/i }));
}

describe('assessment workflow', () => {
  it('runs the five steps and shows the scored result with the exact request contract', async () => {
    const user = userEvent.setup();
    let body: unknown; let key: string | null = null;
    renderApp('/assessments/new', { handlers: [parcelHandler, http.post(`${API}/api/v1/assessments`, async ({ request }) => {
      body = await request.json(); key = request.headers.get('Idempotency-Key');
      return HttpResponse.json(undecidedCompleted, { status: 201 });
    })] });
    await fillWizard(user);
    expect(await screen.findByText('5. Assessment result')).toBeInTheDocument();
    expect(body).toEqual({ parcelId: parcel.parcelId, loanTerms: { loanAmountInr: 150000, loanToSofRatio: 0.85, financedCrop: 'WHEAT', financedSeason: 'RABI_2023_24' } });
    expect(key).toMatch(/^web-[0-9a-f-]{36}$/);
    expect(screen.getByTestId('risk-score')).toHaveTextContent('9');
    expect(screen.getByText(/not a loan approval or rejection/)).toBeInTheDocument();
    expect(screen.getByTestId('risk-increasing')).toBeInTheDocument();
    expect(screen.getByTestId('disclaimers')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Record officer decision' })).toBeInTheDocument();
  });

  it('shows a partial result without any score and explains why', async () => {
    const user = userEvent.setup();
    renderApp('/assessments/new', { handlers: [parcelHandler, http.post(`${API}/api/v1/assessments`, () => HttpResponse.json(partialAssessment, { status: 201 }))] });
    await fillWizard(user);
    expect(await screen.findByTestId('no-score')).toHaveTextContent(/does not guess/);
    expect(screen.queryByTestId('risk-score')).not.toBeInTheDocument();
    expect(screen.queryByTestId('risk-increasing')).not.toBeInTheDocument();
  });

  it('reports engine outages and lets the officer retry with the same idempotency key', async () => {
    const user = userEvent.setup();
    const keys: Array<string | null> = [];
    renderApp('/assessments/new', { handlers: [parcelHandler, http.post(`${API}/api/v1/assessments`, ({ request }) => {
      keys.push(request.headers.get('Idempotency-Key'));
      return keys.length === 1 ? problem(503, 'ENGINE_UNAVAILABLE', 'down') : HttpResponse.json(undecidedCompleted, { status: 201 });
    })] });
    await fillWizard(user);
    expect(await screen.findByText(/assessment engine is unavailable/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText('5. Assessment result')).toBeInTheDocument();
    expect(keys[0]).toBe(keys[1]);
  });

  it('explains an unregistered parcel and blocks continuing', async () => {
    const user = userEvent.setup();
    renderApp('/assessments/new', { handlers: [parcelHandler] });
    await user.type(await screen.findByLabelText('Parcel ID'), 'UNKNOWN-1');
    await user.click(screen.getByRole('button', { name: 'Find' }));
    expect(await screen.findByText('Parcel not registered')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /continue/i })).toBeDisabled();
  });
});

describe('assessment details', () => {
  const detail = (a: typeof completedAssessment, roles = ['RISK_ANALYST'] as const) => renderApp(`/assessments/${a.assessmentId}`, {
    roles: [...roles],
    handlers: [http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(a)), http.get(`${API}/api/v1/model-info`, () => HttpResponse.json(modelInfo))],
  });

  it('renders all thirteen dashboard sections and splits factors by SHAP direction', async () => {
    detail(completedAssessment);
    for (const h of ['1. Overview', '2. Risk estimate', '3. Agricultural benchmark comparison',
      '4. YES / NO indicator findings', '5. Agricultural risk indicators and red flags',
      '6. Interactive farm health map', '7. Evidence quality and reliability',
      '8. Agricultural indicators (raw engine output)', '9. Explanation and reason codes',
      '10. Parcel and loan terms', '11. Data sources and provenance', '12. Warnings and limitations',
      '13. Model information']) {
      expect(await screen.findByRole('heading', { name: h })).toBeInTheDocument();
    }
    const inc = within(screen.getByTestId('risk-increasing')).getAllByRole('listitem');
    const prot = within(screen.getByTestId('risk-protective')).getAllByRole('listitem');
    expect(inc[0]).toHaveTextContent('+0.302');
    expect(prot[0]).toHaveTextContent('-0.459');
    expect(screen.getByTestId('decision-summary')).toHaveTextContent('dev-officer');
    expect(screen.getByText('Reason codes')).toBeInTheDocument();
    expect(await screen.findByText('from GET /model-info')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Record officer decision' })).not.toBeInTheDocument();
  });

  it('never shows a score for partial results, even if risk were present', async () => {
    detail({ ...partialAssessment, risk: { probability: 0.5, score: 50, band: 'High', modelVersion: 'x' } });
    expect(await screen.findByTestId('no-score')).toBeInTheDocument();
    expect(screen.queryByTestId('risk-score')).not.toBeInTheDocument();
    expect(screen.getByText('No explanation available')).toBeInTheDocument();
    expect(screen.getByText(/Missing model inputs \(36\)/)).toBeInTheDocument();
  });

  it('explains failed results and offers no decision', async () => {
    detail(failedAssessment, ['LOAN_OFFICER'] as never);
    expect(await screen.findByTestId('no-score')).toHaveTextContent(/The assessment failed/);
    expect(screen.getByText('Failed assessments cannot carry a decision.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Record officer decision' })).not.toBeInTheDocument();
  });

  it('does not request model info for loan officers (not permitted by the API)', async () => {
    const requests: Request[] = [];
    renderApp(`/assessments/${undecidedCompleted.assessmentId}`, { roles: ['LOAN_OFFICER'], requests,
      handlers: [http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(undecidedCompleted))] });
    expect(await screen.findByRole('link', { name: 'Record officer decision' })).toBeInTheDocument();
    expect(requests.some((r) => r.url.includes('model-info'))).toBe(false);
  });

  it('shows not found for unknown assessments', async () => {
    renderApp('/assessments/does-not-exist', { roles: ['ADMIN'], handlers: [http.get(`${API}/api/v1/assessments/:id`, () => problem(404, 'ASSESSMENT_NOT_FOUND', 'Assessment not found'))] });
    expect(await screen.findByText('Assessment not found')).toBeInTheDocument();
  });
});
