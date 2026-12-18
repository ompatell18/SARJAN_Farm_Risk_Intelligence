import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { FakeAuthClient, API, renderApp, problem } from '../test/utils';

describe('authentication', () => {
  it('shows a signing-in screen until Keycloak init resolves', async () => {
    const auth = new FakeAuthClient();
    let resolve!: (v: boolean) => void;
    auth.initResult = new Promise((r) => { resolve = r; });
    renderApp('/', { auth });
    expect(screen.getByText('Signing you in…')).toBeInTheDocument();
    await act(async () => resolve(true));
    expect(await screen.findByTestId('current-user')).toHaveTextContent('dev-user');
  });

  it('shows an error screen with retry when the identity service is down', async () => {
    const auth = new FakeAuthClient();
    auth.initResult = Promise.reject(new Error('down'));
    renderApp('/', { auth });
    expect(await screen.findByText('Sign-in is unavailable')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /try again/i }));
    expect(auth.logins).toBe(1);
  });

  it('switches to the session-expired screen when the session is lost', async () => {
    const auth = new FakeAuthClient();
    renderApp('/', { auth });
    await screen.findByTestId('current-user');
    act(() => auth.loseSession());
    expect(await screen.findByText('Your session has ended')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /sign in again/i }));
    expect(auth.logins).toBe(1);
  });

  it('treats a 401 that survives a refresh as an expired session', async () => {
    const auth = new FakeAuthClient();
    auth.refreshFails = true;
    renderApp('/', { auth, handlers: [http.get(`${API}/api/v1/me`, () => problem(401, 'INVALID_TOKEN', 'expired'))] });
    expect(await screen.findByText('Your session has ended')).toBeInTheDocument();
  });

  it('signs out through Keycloak', async () => {
    const auth = new FakeAuthClient();
    renderApp('/', { auth });
    await userEvent.click(await screen.findByRole('button', { name: /sign out/i }));
    expect(auth.logouts).toBe(1);
  });

  it('never writes tokens to web storage', async () => {
    renderApp('/', { auth: new FakeAuthClient() });
    await screen.findByTestId('current-user');
    await waitFor(() => expect(Object.keys(localStorage)).toEqual([]));
    expect(Object.keys(sessionStorage)).toEqual([]);
    expect(document.cookie).toBe('');
  });

  it('takes roles only from GET /api/v1/me', async () => {
    renderApp('/', { roles: ['RISK_ANALYST'], handlers: [http.get(`${API}/api/v1/model-info`, () => HttpResponse.json({ model_version: 'x' }))] });
    expect(await screen.findByText('Risk analyst', { selector: 'span' })).toBeInTheDocument();
  });
});
