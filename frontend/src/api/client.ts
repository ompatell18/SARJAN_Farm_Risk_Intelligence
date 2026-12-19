import { ApiError } from './errors';

export interface TokenSource {
  /** A currently valid access token (refreshed if it is about to expire). Rejects when the session is over. */
  getToken(): Promise<string>;
  /** Forces a refresh after the API answered 401; rejects when the session cannot be renewed. */
  refreshToken(): Promise<string>;
  /** Called when the session cannot be renewed (refresh failed or the API still answers 401). */
  onSessionExpired(): void;
}

export interface ApiClientOptions {
  baseUrl: string;
  timeoutMs: number;
  tokens: TokenSource;
  fetchImpl?: typeof fetch;
}

type Query = Record<string, string | number | boolean | undefined | null>;

export interface RequestOptions {
  query?: Query;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export interface ApiResponse<T> {
  data: T;
  status: number;
  requestId: string | null;
}

/**
 * The single HTTP client for the Java Core API. Adds the bearer token, a timeout, JSON handling and
 * problem+json parsing; retries once after a 401 with a refreshed token, then reports the session as expired.
 * It never talks to the Python engine.
 */
export class ApiClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;
  private readonly tokens: TokenSource;
  private readonly fetchImpl: typeof fetch;

  constructor(opts: ApiClientOptions) {
    this.baseUrl = opts.baseUrl.replace(/\/+$/, '');
    this.timeoutMs = opts.timeoutMs;
    this.tokens = opts.tokens;
    this.fetchImpl = opts.fetchImpl ?? ((...args) => globalThis.fetch(...args));
  }

  get<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    return this.send<T>('GET', path, opts).then((r) => r.data);
  }

  post<T>(path: string, body: unknown, opts: RequestOptions = {}): Promise<ApiResponse<T>> {
    return this.send<T>('POST', path, { ...opts, body });
  }

  put<T>(path: string, body: unknown, opts: RequestOptions = {}): Promise<ApiResponse<T>> {
    return this.send<T>('PUT', path, { ...opts, body });
  }

  url(path: string, query?: Query): string {
    const url = new URL(this.baseUrl + path);
    for (const [k, v] of Object.entries(query ?? {})) {
      if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v));
    }
    return url.toString();
  }

  async send<T>(method: 'GET' | 'POST' | 'PUT', path: string, opts: RequestOptions = {}): Promise<ApiResponse<T>> {
    let token: string;
    try {
      token = await this.tokens.getToken();
    } catch {
      this.tokens.onSessionExpired();
      throw new ApiError(401, 'UNAUTHENTICATED', 'Your session has ended. Please sign in again.');
    }
    let response = await this.attempt(method, path, opts, token);
    if (response.status === 401) {
      try {
        token = await this.tokens.refreshToken();
      } catch {
        this.tokens.onSessionExpired();
        throw await toApiError(response);
      }
      response = await this.attempt(method, path, opts, token);
      if (response.status === 401) {
        this.tokens.onSessionExpired();
      }
    }
    if (!response.ok) {
      throw await toApiError(response);
    }
    const requestId = response.headers.get('X-Request-Id');
    const text = await response.text();
    let data: T;
    try {
      data = (text ? JSON.parse(text) : null) as T;
    } catch {
      throw new ApiError(response.status, 'INVALID_RESPONSE', 'The API returned a response that is not JSON.', [], requestId);
    }
    return { data, status: response.status, requestId };
  }

  private async attempt(method: string, path: string, opts: RequestOptions, token: string): Promise<Response> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(new DOMException('timeout', 'TimeoutError')), this.timeoutMs);
    const onAbort = () => controller.abort(opts.signal?.reason);
    opts.signal?.addEventListener('abort', onAbort, { once: true });
    const headers: Record<string, string> = { Accept: 'application/json', Authorization: `Bearer ${token}`, ...opts.headers };
    if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
    try {
      return await this.fetchImpl(this.url(path, opts.query), {
        method,
        headers,
        body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
        signal: controller.signal,
        credentials: 'omit',
        cache: 'no-store',
        redirect: 'error',
      });
    } catch (e) {
      if (opts.signal?.aborted) throw e;
      if (controller.signal.aborted) {
        throw new ApiError(0, 'TIMEOUT', `The request took longer than ${Math.round(this.timeoutMs / 1000)} s and was cancelled.`);
      }
      throw new ApiError(0, 'NETWORK_ERROR', 'The Kshetrapal API could not be reached.');
    } finally {
      clearTimeout(timer);
      opts.signal?.removeEventListener('abort', onAbort);
    }
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get('X-Request-Id');
  let body: Record<string, unknown> = {};
  try {
    body = (await response.json()) as Record<string, unknown>;
  } catch {
    // non-JSON error body: fall back to the HTTP status
  }
  const code = typeof body.code === 'string' ? body.code : `HTTP_${response.status}`;
  const detail = typeof body.detail === 'string' ? body.detail : response.statusText || `HTTP ${response.status}`;
  const errors = Array.isArray(body.errors) ? body.errors.filter((e): e is string => typeof e === 'string') : [];
  const rid = typeof body.requestId === 'string' ? body.requestId : requestId;
  return new ApiError(response.status, code, detail, errors, rid);
}
