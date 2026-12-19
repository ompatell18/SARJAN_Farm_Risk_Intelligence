import Keycloak from 'keycloak-js';
import type { AppConfig } from '../config/env';

/** What the app needs from an identity provider; implemented with keycloak-js, faked in tests. */
export interface AuthClient {
  /** Completes or starts the login (redirects to Keycloak when there is no session). Resolves true when signed in. */
  init(): Promise<boolean>;
  /** A token valid for at least `minValiditySeconds`, refreshing it first if needed. */
  getToken(minValiditySeconds?: number): Promise<string>;
  /** Refreshes unconditionally (after the API answered 401). */
  refresh(): Promise<string>;
  login(): Promise<void>;
  logout(): Promise<void>;
  /** Registers a callback for a session that can no longer be refreshed. */
  onSessionLost(callback: () => void): void;
}

/**
 * keycloak-js with Authorization Code + PKCE (S256) against the public client `kshetrapal-web`. Tokens stay in
 * the adapter's memory: nothing is written to localStorage, sessionStorage or cookies by this app, so a page
 * reload signs in again through Keycloak's own session (SSO cookie on the Keycloak origin).
 */
export class KeycloakAuthClient implements AuthClient {
  private readonly kc: Keycloak;
  private initPromise: Promise<boolean> | null = null;
  private lostCallbacks: Array<() => void> = [];

  constructor(config: AppConfig) {
    this.kc = new Keycloak({ url: config.keycloakUrl, realm: config.keycloakRealm, clientId: config.keycloakClientId });
    this.kc.onTokenExpired = () => {
      this.kc.updateToken(30).catch(() => this.sessionLost());
    };
    this.kc.onAuthRefreshError = () => this.sessionLost();
    this.kc.onAuthLogout = () => this.sessionLost();
  }

  init(): Promise<boolean> {
    // memoised: React StrictMode mounts effects twice, and keycloak-js may be initialised only once
    this.initPromise ??= this.kc.init({
      onLoad: 'login-required',
      pkceMethod: 'S256',
      checkLoginIframe: false,
      responseMode: 'fragment',
      enableLogging: false,
    });
    return this.initPromise;
  }

  async getToken(minValiditySeconds = 30): Promise<string> {
    await this.kc.updateToken(minValiditySeconds);
    if (!this.kc.token) throw new Error('No access token');
    return this.kc.token;
  }

  async refresh(): Promise<string> {
    await this.kc.updateToken(-1);
    if (!this.kc.token) throw new Error('No access token');
    return this.kc.token;
  }

  login(): Promise<void> {
    return this.kc.login();
  }

  logout(): Promise<void> {
    return this.kc.logout({ redirectUri: window.location.origin + '/' });
  }

  onSessionLost(callback: () => void): void {
    this.lostCallbacks.push(callback);
  }

  private sessionLost(): void {
    this.kc.clearToken();
    this.lostCallbacks.forEach((cb) => cb());
  }
}
