import type { AuthClient } from './authClient';

/**
 * Hackathon demo auth: skips Keycloak entirely. Instantly authenticates as a
 * fake user and hands out a static placeholder token. Swap back to
 * KeycloakAuthClient when the real identity service is reachable.
 */
export class MockAuthClient implements AuthClient {
  private readonly token =
    'demo.' +
    btoa(JSON.stringify({ sub: 'demo-user', preferred_username: 'demo', roles: ['user', 'admin'] })) +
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
    // no-op: reload keeps us signed in
    window.location.reload();
  }

  onSessionLost(): void {
    // no-op: the mock session never expires
  }
}
