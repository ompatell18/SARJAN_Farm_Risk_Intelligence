import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { Role } from '../../api/types';
import modelInfo from '../../test/fixtures/model_info.json';
import { API, renderApp } from '../../test/utils';

const modelHandler = http.get(`${API}/api/v1/model-info`, () => HttpResponse.json(modelInfo));

async function navLabels() {
  const nav = await screen.findByRole('navigation', { name: 'Main' });
  return within(nav).getAllByRole('link').map((l) => l.textContent);
}

describe('role-based navigation', () => {
  it.each<[Role, string[]]>([
    ['LOAN_OFFICER', ['Dashboard', 'Register parcel', 'New assessment', 'Assessment history', 'Record decisions']],
    ['CREDIT_MANAGER', ['Dashboard', 'Assessment history', 'Decision review', 'Model information']],
    ['RISK_ANALYST', ['Dashboard', 'Assessment history', 'Indicators & explanations', 'Model information']],
    ['ADMIN', ['Dashboard', 'Parcel management', 'Assessment history', 'Model information', 'Audit events']],
  ])('%s sees only its own items', async (role, expected) => {
    renderApp('/', { roles: [role] });
    expect(await navLabels()).toEqual(expected);
  });

  it('a token without a SARJAN role sees no navigation', async () => {
    renderApp('/', { roles: [] });
    expect(await screen.findByText('No SARJAN role')).toBeInTheDocument();
    expect(within(screen.getByRole('navigation', { name: 'Main' })).queryAllByRole('link')).toHaveLength(0);
    expect(await screen.findByText('This screen is not available for your role')).toBeInTheDocument();
  });
});

describe('typing a URL manually does not open unauthorised screens', () => {
  it.each<[Role, string]>([
    ['LOAN_OFFICER', '/audit'], ['LOAN_OFFICER', '/model'], ['LOAN_OFFICER', '/decisions'], ['LOAN_OFFICER', '/analysis'], ['LOAN_OFFICER', '/parcels'],
    ['CREDIT_MANAGER', '/parcels/new'], ['CREDIT_MANAGER', '/assessments/new'], ['CREDIT_MANAGER', '/assessments/abc/decision'], ['CREDIT_MANAGER', '/audit'],
    ['RISK_ANALYST', '/assessments/new'], ['RISK_ANALYST', '/decisions'], ['RISK_ANALYST', '/audit'], ['RISK_ANALYST', '/decisions/pending'],
  ])('%s → %s shows the not-available notice and calls no protected API', async (role, path) => {
    const requests: Request[] = [];
    renderApp(path, { roles: [role], requests });
    expect(await screen.findByText('This screen is not available for your role')).toBeInTheDocument();
    const paths = requests.map((r) => new URL(r.url).pathname);
    expect(paths.every((p) => p === '/api/v1/me')).toBe(true);
  });

  it.each<[Role, string, string]>([
    ['ADMIN', '/audit', 'Audit events'],
    ['CREDIT_MANAGER', '/decisions', 'Decision review'],
    ['RISK_ANALYST', '/model', 'Model information'],
    ['LOAN_OFFICER', '/parcels/new', 'Register a parcel'],
  ])('%s can open %s', async (role, path, heading) => {
    renderApp(path, { roles: [role], handlers: [modelHandler] });
    expect(await screen.findByRole('heading', { level: 1, name: heading })).toBeInTheDocument();
  });

  it('shows the backend 403 if the API still refuses', async () => {
    renderApp('/audit', { roles: ['ADMIN'], handlers: [http.get(`${API}/api/v1/audit-events`, () => HttpResponse.json(
      { code: 'ACCESS_DENIED', status: 403, detail: 'Access is denied', requestId: 'r' }, { status: 403 }))] });
    expect(await screen.findByText('Not permitted')).toBeInTheDocument();
  });

  it('unknown routes show not found', async () => {
    renderApp('/nope', { roles: ['ADMIN'] });
    expect(await screen.findByText('Page not found')).toBeInTheDocument();
  });
});
