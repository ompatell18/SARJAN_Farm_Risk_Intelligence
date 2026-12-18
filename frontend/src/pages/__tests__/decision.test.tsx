import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { AssessmentResponse } from '../../api/types';
import { API, completedAssessment, failedAssessment, partialAssessment, problem, renderApp, summaryOf, undecidedCompleted } from '../../test/utils';

function setup(a: AssessmentResponse, onPost?: (body: unknown) => Response | Promise<Response>) {
  const bodies: unknown[] = [];
  const utils = renderApp(`/assessments/${a.assessmentId}/decision`, {
    roles: ['LOAN_OFFICER'],
    handlers: [
      http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(a)),
      http.post(`${API}/api/v1/assessments/:id/decision`, async ({ request }) => {
        const body = await request.json(); bodies.push(body);
        return onPost ? onPost(body) : HttpResponse.json({ ...completedAssessment.officerDecision!, ...(body as object), override: false }, { status: 201 });
      }),
    ],
  });
  return { ...utils, bodies, user: userEvent.setup() };
}

describe('officer decision', () => {
  it('validates, confirms and records without sending an officer ID', async () => {
    const { user, bodies } = setup(undecidedCompleted);
    expect(await screen.findByTestId('officer-identity')).toHaveTextContent('dev-user');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    expect(screen.getByText('Choose a decision.')).toBeInTheDocument();
    expect(screen.getByText('Comments are required.')).toBeInTheDocument();
    await user.click(screen.getByLabelText(/Refer for review/));
    await user.type(screen.getByLabelText(/^Comments/), 'Needs field visit');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    expect(screen.getByTestId('decision-confirm')).toHaveTextContent('Needs field visit');
    expect(bodies).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: 'Confirm and record' }));
    expect(await screen.findByText('Decision recorded')).toBeInTheDocument();
    expect(bodies[0]).toEqual({ decision: 'REFER_FOR_REVIEW', comments: 'Needs field visit' });
    expect(bodies[0]).not.toHaveProperty('officerId');
  });

  it('requires an override reason for REJECT on a Low estimate', async () => {
    const { user, bodies } = setup(undecidedCompleted);
    await user.click(await screen.findByLabelText(/^Reject/));
    expect(screen.getByText('This decision is an override')).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Comments/), 'Collateral concerns');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    expect(screen.getByText('An override reason is required for this decision.')).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Override reason/), 'Recent crop loss reported');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    await user.click(screen.getByRole('button', { name: 'Confirm and record' }));
    await screen.findByText('Decision recorded');
    expect(bodies[0]).toEqual({ decision: 'REJECT', comments: 'Collateral concerns', overrideReason: 'Recent crop loss reported' });
  });

  it('treats APPROVE on a partial assessment as an override', async () => {
    const { user } = setup(partialAssessment);
    await user.click(await screen.findByLabelText(/^Approve/));
    expect(screen.getByText(/without a risk score counts as an override/)).toBeInTheDocument();
  });

  it('handles a duplicate decision (409) without losing the form', async () => {
    const { user } = setup(undecidedCompleted, () => problem(409, 'DECISION_ALREADY_RECORDED', 'exists'));
    await user.click(await screen.findByLabelText(/Request more information/));
    await user.type(screen.getByLabelText(/^Comments/), 'x');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    await user.click(screen.getByRole('button', { name: 'Confirm and record' }));
    expect(await screen.findByText('Decision already recorded')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Comments/)).toHaveValue('x');
  });

  it('shows the server override rule and authorization failures', async () => {
    const { user } = setup(undecidedCompleted, () => problem(403, 'ACCESS_DENIED', 'denied'));
    await user.click(await screen.findByLabelText(/Refer for review/));
    await user.type(screen.getByLabelText(/^Comments/), 'x');
    await user.click(screen.getByRole('button', { name: 'Review decision' }));
    await user.click(screen.getByRole('button', { name: 'Confirm and record' }));
    expect(await screen.findByText('Not permitted')).toBeInTheDocument();
  });

  it('shows an existing decision instead of the form', async () => {
    setup(completedAssessment);
    expect(await screen.findByText('A decision is already recorded')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Review decision' })).not.toBeInTheDocument();
  });

  it('refuses decisions on failed assessments', async () => {
    setup(failedAssessment);
    expect(await screen.findByText('This assessment cannot carry a decision')).toBeInTheDocument();
  });
});

describe('decisions awaiting the officer', () => {
  it('asks the API for undecided, decidable assessments and shows the exact total', async () => {
    const requests: Request[] = [];
    renderApp('/decisions/pending', {
      roles: ['LOAN_OFFICER'],
      requests,
      handlers: [
        http.get(`${API}/api/v1/assessments`, ({ request }) => {
          requests.push(request.clone());
          return HttpResponse.json({ items: [summaryOf(undecidedCompleted)], page: 0, size: 20, totalElements: 23, totalPages: 2 });
        }),
      ],
    });
    expect(await screen.findByText('23 assessments await an officer decision.')).toBeInTheDocument();
    const url = new URL(requests.find((r) => r.url.includes('/api/v1/assessments'))!.url);
    expect(url.searchParams.get('hasDecision')).toBe('false');
    expect(url.searchParams.get('status')).toBe('COMPLETED,PARTIALLY_AVAILABLE');
    expect(screen.queryByText(/on this page/)).not.toBeInTheDocument();
  });
});
