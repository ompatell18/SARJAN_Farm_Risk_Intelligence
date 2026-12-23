import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { KeycloakAuthClient } from './auth/authClient';
import { MockAuthClient } from './auth/mockAuthClient';
import { loadConfig } from './config/env';
import './index.css';

const config = loadConfig();

// Hackathon demo: VITE_AUTH_MODE=demo bypasses Keycloak entirely.
const authClient =
  import.meta.env.VITE_AUTH_MODE === 'demo'
    ? new MockAuthClient()
    : new KeycloakAuthClient(config);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App config={config} authClient={authClient} />
  </StrictMode>,
);
