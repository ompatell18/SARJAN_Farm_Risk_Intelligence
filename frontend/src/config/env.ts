/** Runtime configuration from Vite environment variables (VITE_*). No secrets live here. */
export interface AppConfig {
  apiBaseUrl: string;
  keycloakUrl: string;
  keycloakRealm: string;
  keycloakClientId: string;
  apiTimeoutMs: number;
}

function required(name: string, value: string | undefined): string {
  if (!value || value.trim() === '') {
    throw new Error(`Missing ${name}: copy frontend/.env.example to frontend/.env.local`);
  }
  return value.trim().replace(/\/+$/, '');
}

function optional(value: string | undefined, fallback: string): string {
  return value && value.trim() !== '' ? value.trim().replace(/\/+$/, '') : fallback;
}

/** `new URL()` needs an absolute URL. When the configured base is relative
 *  (e.g. "/" in the Docker image), resolve it against the current origin.
 *  Endpoint paths already start with "/api/...", so the base must NOT include
 *  "/api" or requests get doubled ("/api/api/..."). Trim a trailing "/api" to
 *  stay backwards-compatible with the old Dockerfile default. */
function absolutize(base: string): string {
  let b = base.replace(/\/api\/?$/, '');
  if (/^https?:\/\//i.test(b)) return b.replace(/\/+$/, '');
  if (typeof window !== 'undefined' && window.location) {
    return window.location.origin + (b && !b.startsWith('/') ? '/' + b : b).replace(/\/+$/, '');
  }
  return b;
}

export function loadConfig(env: Record<string, string | undefined> = import.meta.env): AppConfig {
  const timeout = Number(env.VITE_API_TIMEOUT_MS ?? '45000');
  // In demo mode, Keycloak settings are not used; accept placeholders so the
  // frontend can boot without a reachable identity service.
  const demo = env.VITE_AUTH_MODE === 'demo';
  const rawBase = env.VITE_API_BASE_URL && env.VITE_API_BASE_URL.trim() !== ''
    ? env.VITE_API_BASE_URL.trim()
    : '/';
  return {
    apiBaseUrl: absolutize(rawBase),
    keycloakUrl: demo ? optional(env.VITE_KEYCLOAK_URL, 'about:blank') : required('VITE_KEYCLOAK_URL', env.VITE_KEYCLOAK_URL),
    keycloakRealm: demo ? optional(env.VITE_KEYCLOAK_REALM, 'demo') : required('VITE_KEYCLOAK_REALM', env.VITE_KEYCLOAK_REALM),
    keycloakClientId: demo ? optional(env.VITE_KEYCLOAK_CLIENT_ID, 'demo') : required('VITE_KEYCLOAK_CLIENT_ID', env.VITE_KEYCLOAK_CLIENT_ID),
    apiTimeoutMs: Number.isFinite(timeout) && timeout >= 1000 ? timeout : 45000,
  };
}
