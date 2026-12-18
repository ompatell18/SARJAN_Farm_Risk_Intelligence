import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { KeycloakAuthClient } from './auth/authClient';
import { loadConfig } from './config/env';
import './index.css';

const config = loadConfig();
const authClient = new KeycloakAuthClient(config);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App config={config} authClient={authClient} />
  </StrictMode>,
);
