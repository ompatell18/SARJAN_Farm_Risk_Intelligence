import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { API, completedAssessment, page, renderApp, summaryOf } from '../../test/utils';

const totals: Record<string, number> = { '': 12, COMPLETED: 7, PARTIALLY_AVAILABLE: 3, FAILED: 2, Low: 4, Medium: 2, High: 1 };

describe('dashboard', () => {
  it('shows backend totals, band distribution and recent assessments', async () => {
    renderApp('/', {
      roles: ['CREDIT_MANAGER'],
      handlers: [
        http.get(`${API}/api/v1/assessments`, ({ request }) => {
          const u = new URL(request.url);
          const key = u.searchParams.get('status') ?? u.searchParams.get('riskBand') ?? '';
          if (u.searchParams.get('size') === '1') return HttpResponse.json(page([], totals[key]));
          return HttpResponse.json(page([summaryOf(completedAssessment)], 12));
        }),
        http.get(`${API}/api/v1/decisions`, ({ request }) => HttpResponse.json(page([], new URL(request.url).searchParams.get('override') ? 1 : 5))),
      ],
    });
    expect(await screen.findByRole('heading', { name: 'Welcome, dev-user' })).toBeInTheDocument();
    const stat = (label: string) => screen.getByText(label).parentElement!;
    expect(await within(stat('All assessments')).findByText('12')).toBeInTheDocument();
    expect(within(stat('Completed (scored)')).getByText('7')).toBeInTheDocument();
    expect(within(stat('Failed (no score)')).getByText('2')).toBeInTheDocument();
    expect(await screen.findByRole('img', { name: 'Low 4, Medium 2, High 1' })).toBeInTheDocument();
    expect(within(stat('Decisions')).getByText('5')).toBeInTheDocument();
    expect(screen.getByText(/totals reported by the Kshetrapal API/)).toBeInTheDocument();
    expect(await screen.findByText('SYN-PB-LDH-000001')).toBeInTheDocument();
    const actions = within(screen.getByTestId('quick-actions')).getAllByRole('link').map((a) => a.textContent);
    expect(actions).not.toContain('New assessment');
    expect(actions).toContain('Review decisions');
  });

  it('shows an empty state with no assessments', async () => {
    renderApp('/', { roles: ['LOAN_OFFICER'] });
    expect(await screen.findByText('No assessments yet')).toBeInTheDocument();
  });

  it('opens the sidebar drawer on tablet widths', async () => {
    const { default: userEvent } = await import('@testing-library/user-event');
    renderApp('/', { roles: ['LOAN_OFFICER'] });
    const sidebar = await screen.findByRole('complementary', { name: 'Sidebar' });
    expect(sidebar.className).toContain('-translate-x-full');
    await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }));
    expect(sidebar.className).not.toContain('-translate-x-full');
    await userEvent.click(screen.getByRole('button', { name: 'Close navigation' }));
    expect(sidebar.className).toContain('-translate-x-full');
  });
});
