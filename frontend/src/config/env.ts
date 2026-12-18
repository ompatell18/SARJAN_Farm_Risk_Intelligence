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

export function loadConfig(env: Record<string, string | undefined> = import.meta.env): AppConfig {
  const timeout = Number(env.VITE_API_TIMEOUT_MS ?? '45000');
  return {
    apiBaseUrl: required('VITE_API_BASE_URL', env.VITE_API_BASE_URL),
    keycloakUrl: required('VITE_KEYCLOAK_URL', env.VITE_KEYCLOAK_URL),
    keycloakRealm: required('VITE_KEYCLOAK_REALM', env.VITE_KEYCLOAK_REALM),
    keycloakClientId: required('VITE_KEYCLOAK_CLIENT_ID', env.VITE_KEYCLOAK_CLIENT_ID),
    apiTimeoutMs: Number.isFinite(timeout) && timeout >= 1000 ? timeout : 45000,
  };
}
