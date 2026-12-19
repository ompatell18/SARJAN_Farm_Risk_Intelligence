import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import {
  API,
  completedAssessment,
  narrativeEnabledHandlers,
  renderApp,
  undecidedCompleted,
} from '../../test/utils';

/**
 * Tier-1 narrative UI tests.
 *
 * The baseline tests (in other files) run with the narrative service reported as disabled, so none of
 * the AI cards appear and the existing flows keep passing. Here we explicitly enable the service and
 * verify each AI surface.
 */

describe('AI narrative on the assessment detail page', () => {
  it('does not render the brief card when narrative is disabled', async () => {
    renderApp(`/assessments/${completedAssessment.assessmentId}`, {
      handlers: [http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(completedAssessment))],
    });
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.queryByTestId('ai-brief')).not.toBeInTheDocument();
    expect(screen.queryByTestId('farmer-letter')).not.toBeInTheDocument();
  });

  it('renders the brief card when enabled and generates on click', async () => {
    const user = userEvent.setup();
    renderApp(`/assessments/${completedAssessment.assessmentId}`, {
      handlers: [
        http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(completedAssessment)),
        ...narrativeEnabledHandlers({ briefText: 'Grounded brief here.' }),
      ],
    });
    const card = await screen.findByTestId('ai-brief');
    await user.click(within(card).getByRole('button', { name: /Generate brief/ }));
    expect(await screen.findByTestId('ai-brief-text')).toHaveTextContent('Grounded brief here.');
  });

  it('shows the farmer letter with language selector', async () => {
    const user = userEvent.setup();
    renderApp(`/assessments/${completedAssessment.assessmentId}`, {
      handlers: [
        http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(completedAssessment)),
        ...narrativeEnabledHandlers({ letterText: 'नमस्ते किसान जी' }),
      ],
    });
    const card = await screen.findByTestId('farmer-letter');
    const select = within(card).getByLabelText(/Language/);
    await user.selectOptions(select, 'hi');
    await user.click(within(card).getByRole('button', { name: /Generate letter/ }));
    expect(await screen.findByTestId('farmer-letter-text')).toHaveTextContent('नमस्ते किसान जी');
  });
});

describe('AI helpers on the decision page', () => {
  it('drafts a comment and adopts it into the textarea', async () => {
    const user = userEvent.setup();
    renderApp(`/assessments/${undecidedCompleted.assessmentId}/decision`, {
      handlers: [
        http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(undecidedCompleted)),
        ...narrativeEnabledHandlers({ draftText: 'Low drought exposure supports approval.' }),
      ],
    });
    await screen.findByText('Your decision');
    await user.click(screen.getByLabelText(/^Approve/));
    const draft = await screen.findByTestId('draft-comment');
    await user.click(within(draft).getByRole('button', { name: /Suggest comment/ }));
    expect(await screen.findByTestId('draft-comment-text')).toHaveTextContent('Low drought exposure');
    await user.click(screen.getByRole('button', { name: /Use this draft/ }));
    const comments = screen.getByLabelText(/^Comments/) as HTMLTextAreaElement;
    expect(comments.value).toContain('Low drought exposure');
  });

  it('shows the override coach only on an override decision', async () => {
    const user = userEvent.setup();
    renderApp(`/assessments/${undecidedCompleted.assessmentId}/decision`, {
      handlers: [
        http.get(`${API}/api/v1/assessments/:id`, () => HttpResponse.json(undecidedCompleted)),
        ...narrativeEnabledHandlers({ coachText: 'You are overriding drought factor DRT03.' }),
      ],
    });
    await screen.findByText('Your decision');
    // Approve on Low = not an override, so the coach is hidden.
    await user.click(screen.getByLabelText(/^Approve/));
    expect(screen.queryByTestId('override-coach')).not.toBeInTheDocument();
    // Reject on Low IS an override.
    await user.click(screen.getByLabelText(/^Reject/));
    const coach = await screen.findByTestId('override-coach');
    await user.click(within(coach).getByRole('button', { name: /Coach my override/ }));
    expect(await screen.findByTestId('override-coach-text')).toHaveTextContent('DRT03');
    await user.click(within(coach).getByRole('button', { name: /Use this draft/ }));
    const reason = screen.getByLabelText(/^Override reason/) as HTMLTextAreaElement;
    expect(reason.value).toContain('DRT03');
  });
});
