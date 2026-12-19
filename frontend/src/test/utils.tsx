import { render } from '@testing-library/react';
import { http, HttpResponse, type HttpHandler } from 'msw';
import { createMemoryRouter } from 'react-router';
import { App } from '../App';
import { createQueryClient } from '../api/ApiProvider';
import type { AssessmentResponse, CurrentUser, PageResponse, Role } from '../api/types';
import type { AuthClient } from '../auth/authClient';
import type { AppConfig } from '../config/env';
import { routes } from '../routes';
import completed from './fixtures/assessment_completed.json';
import partialEngine from './fixtures/engine_partial_insufficient.json';
import failedEngine from './fixtures/engine_failed_invalid_geometry.json';
import { server } from './server';

export const API = 'http://api.test';
export const config: AppConfig = { apiBaseUrl: API, keycloakUrl: 'http://kc.test', keycloakRealm: 'kshetrapal', keycloakClientId: 'kshetrapal-web', apiTimeoutMs: 5000 };

/** In-memory stand-in for keycloak-js. */
export class FakeAuthClient implements AuthClient {
  token = 'test-access-token';
  initResult: Promise<boolean> = Promise.resolve(true);
  refreshFails = false;
  logins = 0;
  logouts = 0;
  private lost: Array<() => void> = [];
  init() { return this.initResult; }
  async getToken() { return this.token; }
  async refresh() { if (this.refreshFails) throw new Error('refresh failed'); this.token = 'refreshed-token'; return this.token; }
  async login() { this.logins++; }
  async logout() { this.logouts++; }
  onSessionLost(cb: () => void) { this.lost.push(cb); }
  loseSession() { this.lost.forEach((cb) => cb()); }
}

export function user(roles: Role[], username = 'dev-user'): CurrentUser {
  return { subject: '00000000-0000-4000-8000-000000000001', username, roles, tokenExpiresAt: null };
}

export function page<T>(items: T[], totalElements = items.length): PageResponse<T> {
  return { items, page: 0, size: 20, totalElements, totalPages: Math.max(1, Math.ceil(totalElements / 20)) };
}

export const completedAssessment = completed as unknown as AssessmentResponse;

export const undecidedCompleted: AssessmentResponse = { ...completedAssessment, officerDecision: null };

export const partialAssessment: AssessmentResponse = {
  ...completedAssessment,
  assessmentId: '11111111-1111-4111-8111-111111111111',
  status: 'PARTIALLY_AVAILABLE',
  errorCode: 'INSUFFICIENT_INDICATOR_DATA',
  risk: null,
  officerDecision: null,
  result: partialEngine,
};

export const failedAssessment: AssessmentResponse = {
  ...completedAssessment,
  assessmentId: '22222222-2222-4222-8222-222222222222',
  status: 'FAILED',
  errorCode: 'INVALID_GEOMETRY',
  risk: null,
  officerDecision: null,
  result: failedEngine,
};

export function summaryOf(a: AssessmentResponse) {
  return {
    assessmentId: a.assessmentId, applicationId: a.applicationId, parcelId: a.parcelId, status: a.status, errorCode: a.errorCode,
    risk: a.risk, usesSyntheticData: a.usesSyntheticData, hasOfficerDecision: !!a.officerDecision, createdAt: a.createdAt,
  };
}

/** Default handlers: /me for the given roles and empty lists everywhere else. Records every request. */
export function baseHandlers(roles: Role[], requests: Request[] = []): HttpHandler[] {
  const log = (r: Request) => { requests.push(r.clone()); };
  return [
    http.get(`${API}/api/v1/me`, ({ request }) => { log(request); return HttpResponse.json(user(roles)); }),
    http.get(`${API}/api/v1/assessments`, ({ request }) => { log(request); return HttpResponse.json(page([])); }),
    http.get(`${API}/api/v1/decisions`, ({ request }) => { log(request); return HttpResponse.json(page([])); }),
    http.get(`${API}/api/v1/audit-events`, ({ request }) => { log(request); return HttpResponse.json(page([])); }),
    // Narrative is disabled by default in tests so the AI cards stay hidden; AI-specific tests
    // override this handler with narrativeEnabledHandlers().
    http.get(`${API}/api/v1/narrative/health`, ({ request }) => {
      log(request);
      return HttpResponse.json({ enabled: false, model: null, cache_size: 0 });
    }),
  ];
}

/** Opt-in: narrative enabled, with fake brief/draft/coach/letter responders. */
export function narrativeEnabledHandlers(opts: {
  briefText?: string; draftText?: string; coachText?: string; letterText?: string;
} = {}): HttpHandler[] {
  const meta = {
    model: 'fake-model', cached: false, prompt_tokens: 10, completion_tokens: 20,
    duration_ms: 42, generated_at: 1700000000,
  };
  return [
    http.get(`${API}/api/v1/narrative/health`, () =>
      HttpResponse.json({ enabled: true, model: 'fake-model', cache_size: 0 })),
    http.post(`${API}/api/v1/narrative/brief`, () =>
      HttpResponse.json({ text: opts.briefText ?? 'AI brief text.', meta: { ...meta, kind: 'brief' } })),
    http.post(`${API}/api/v1/narrative/draft-comment`, () =>
      HttpResponse.json({ text: opts.draftText ?? 'AI draft comment.', meta: { ...meta, kind: 'draft_comment' } })),
    http.post(`${API}/api/v1/narrative/override-coach`, () =>
      HttpResponse.json({ text: opts.coachText ?? 'AI override coach.', meta: { ...meta, kind: 'override_coach' } })),
    http.post(`${API}/api/v1/narrative/farmer-letter`, () =>
      HttpResponse.json({ text: opts.letterText ?? 'AI farmer letter.', meta: { ...meta, kind: 'farmer_letter' } })),
  ];
}

export function problem(status: number, code: string, detail: string, errors?: string[]) {
  return HttpResponse.json({ type: 'about:blank', title: code, status, detail, code, requestId: 'req-test-1', ...(errors ? { errors } : {}) },
    { status, headers: { 'Content-Type': 'application/problem+json' } });
}

export function renderApp(path: string, { roles = ['LOAN_OFFICER'] as Role[], handlers = [] as HttpHandler[], auth = new FakeAuthClient(), requests = [] as Request[] } = {}) {
  server.use(...handlers, ...baseHandlers(roles, requests));
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const qc = createQueryClient();
  qc.setDefaultOptions({ queries: { ...qc.getDefaultOptions().queries, retry: false } });
  const utils = render(<App config={config} authClient={auth} router={router} queryClient={qc} />);
  return { ...utils, router, auth, requests };
}
