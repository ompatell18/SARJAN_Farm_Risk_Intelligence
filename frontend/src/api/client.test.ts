import { http, HttpResponse, delay } from 'msw';
import { describe, expect, it, vi } from 'vitest';
import { server } from '../test/server';
import { API, problem } from '../test/utils';
import { ApiClient, type TokenSource } from './client';
import { ApiError } from './errors';
import { endpoints } from './endpoints';

function tokens(over: Partial<TokenSource> = {}): TokenSource & { expired: ReturnType<typeof vi.fn> } {
  const expired = vi.fn();
  return { getToken: async () => 't1', refreshToken: async () => 't2', onSessionExpired: expired, expired, ...over } as never;
}

describe('ApiClient', () => {
  it('sends the bearer token and query filters, omitting empty ones', async () => {
    let seen: Request | undefined;
    server.use(http.get(`${API}/api/v1/assessments`, ({ request }) => { seen = request; return HttpResponse.json({ items: [], page: 0, size: 20, totalElements: 0, totalPages: 0 }); }));
    const api = endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: tokens() }));
    await api.listAssessments({ status: 'COMPLETED', riskBand: 'High', parcelId: '', page: 2 });
    const url = new URL(seen!.url);
    expect(seen!.headers.get('Authorization')).toBe('Bearer t1');
    expect(url.searchParams.get('status')).toBe('COMPLETED');
    expect(url.searchParams.get('riskBand')).toBe('High');
    expect(url.searchParams.get('page')).toBe('2');
    expect(url.searchParams.has('parcelId')).toBe(false);
  });

  it('parses problem+json into ApiError with code, errors and requestId', async () => {
    server.use(http.post(`${API}/api/v1/parcels`, () => problem(400, 'VALIDATION_FAILED', 'Request validation failed', ['parcelId: must not be blank'])));
    const api = endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: tokens() }));
    const err = await api.registerParcel({ parcelId: '', boundaryWkt: '' }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 400, code: 'VALIDATION_FAILED', errors: ['parcelId: must not be blank'], requestId: 'req-test-1' });
  });

  it('refreshes once after a 401 and retries with the new token', async () => {
    const auths: string[] = [];
    server.use(http.get(`${API}/api/v1/me`, ({ request }) => {
      auths.push(request.headers.get('Authorization') ?? '');
      return auths.length === 1 ? problem(401, 'INVALID_TOKEN', 'expired') : HttpResponse.json({ subject: 's', username: 'u', roles: [], tokenExpiresAt: null });
    }));
    const t = tokens();
    const me = await endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: t })).me();
    expect(me.username).toBe('u');
    expect(auths).toEqual(['Bearer t1', 'Bearer t2']);
    expect(t.expired).not.toHaveBeenCalled();
  });

  it('reports the session as expired when refresh fails or the API keeps answering 401', async () => {
    server.use(http.get(`${API}/api/v1/me`, () => problem(401, 'INVALID_TOKEN', 'expired')));
    const t1 = tokens({ refreshToken: async () => { throw new Error('no'); } });
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: t1 })).me()).rejects.toMatchObject({ status: 401 });
    expect(t1.expired).toHaveBeenCalledTimes(1);
    const t2 = tokens();
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: t2 })).me()).rejects.toMatchObject({ code: 'INVALID_TOKEN' });
    expect(t2.expired).toHaveBeenCalledTimes(1);
  });

  it('does not call the API at all when no token can be obtained', async () => {
    const t = tokens({ getToken: async () => { throw new Error('logged out'); } });
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: t })).me()).rejects.toMatchObject({ code: 'UNAUTHENTICATED' });
    expect(t.expired).toHaveBeenCalled();
  });

  it('passes 403 through without logging the user out', async () => {
    server.use(http.get(`${API}/api/v1/audit-events`, () => problem(403, 'ACCESS_DENIED', 'Access is denied')));
    const t = tokens();
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: t })).listAuditEvents()).rejects.toMatchObject({ status: 403, isForbidden: true });
    expect(t.expired).not.toHaveBeenCalled();
  });

  it('times out slow requests and maps network failures', async () => {
    server.use(http.get(`${API}/api/v1/model-info`, async () => { await delay(500); return HttpResponse.json({}); }));
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 50, tokens: tokens() })).modelInfo()).rejects.toMatchObject({ code: 'TIMEOUT' });
    server.use(http.get(`${API}/api/v1/model-info`, () => HttpResponse.error()));
    await expect(endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: tokens() })).modelInfo()).rejects.toMatchObject({ code: 'NETWORK_ERROR' });
  });

  it('sends the Idempotency-Key and reports 201 vs 200 replay', async () => {
    let key: string | null = null;
    let calls = 0;
    server.use(http.post(`${API}/api/v1/assessments`, ({ request }) => {
      key = request.headers.get('Idempotency-Key'); calls++;
      return HttpResponse.json({ assessmentId: 'a' }, { status: calls === 1 ? 201 : 200 });
    }));
    const api = endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: tokens() }));
    expect((await api.createAssessment({ parcelId: 'p', loanTerms: { loanAmountInr: 1, loanToSofRatio: 1 } }, 'web-key-12345')).created).toBe(true);
    expect((await api.createAssessment({ parcelId: 'p', loanTerms: { loanAmountInr: 1, loanToSofRatio: 1 } }, 'web-key-12345')).created).toBe(false);
    expect(key).toBe('web-key-12345');
  });

  it('encodes path parameters', async () => {
    let path = '';
    server.use(http.get(`${API}/api/v1/parcels/:id`, ({ request }) => { path = new URL(request.url).pathname; return HttpResponse.json({}); }));
    await endpoints(new ApiClient({ baseUrl: API, timeoutMs: 2000, tokens: tokens() })).getParcel('a/b c');
    expect(path).toBe('/api/v1/parcels/a%2Fb%20c');
  });
});
