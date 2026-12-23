import type { AuthClient } from './authClient';

/**
 * Hackathon demo auth: skips Keycloak entirely. Instantly authenticates as a
 * fake user and hands out a static placeholder token. Swap back to
 * KeycloakAuthClient when the real identity service is reachable.
 */
export class MockAuthClient implements AuthClient {
  // Matches the Keycloak realm's seeded dev-admin user. The backend is not
  // verifying the signature in demo mode, so the payload only needs to look right.
  private readonly token =
    'eyJhbGciOiJIUzI1NiJ9.' +
    btoa(JSON.stringify({
      sub: '8c0fe1e0-3d7a-4a5b-9c2e-7c7f6d2a3b11',
      preferred_username: 'dev-admin',
      email: 'dev-admin@kshetrapal.invalid',
      given_name: 'Dev',
      family_name: 'Admin',
      realm_access: { roles: ['ADMIN'] },
    })) +
    '.signature';

  async init(): Promise<boolean> {
    return true;
  }

  async getToken(): Promise<string> {
    return this.token;
  }

  async refresh(): Promise<string> {
    return this.token;
  }

  async login(): Promise<void> {
    // no-op: already "signed in"
  }

  async logout(): Promise<void> {
    try {
      window.localStorage.removeItem('kshetrapal.demo.role');
    } catch {
      // ignore storage errors
    }
    window.location.assign('/');
  }

  onSessionLost(): void {
    // no-op: the mock session never expires
  }
}
