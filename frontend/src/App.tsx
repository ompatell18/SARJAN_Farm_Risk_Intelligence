import type { QueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { RouterProvider, createBrowserRouter, type createMemoryRouter } from 'react-router';
import { ApiProvider } from './api/ApiProvider';
import { AuthGate } from './auth/AuthGate';
import { AuthProvider } from './auth/AuthProvider';
import type { AuthClient } from './auth/authClient';
import type { AppConfig } from './config/env';
import { routes } from './routes';

type Router = ReturnType<typeof createBrowserRouter> | ReturnType<typeof createMemoryRouter>;

export function App({ config, authClient, router, queryClient }: {
  config: AppConfig;
  authClient: AuthClient;
  router?: Router;
  queryClient?: QueryClient;
}) {
  const [r] = useState<Router>(() => router ?? createBrowserRouter(routes));
  return (
    <AuthProvider client={authClient}>
      <AuthGate>
        <ApiProvider baseUrl={config.apiBaseUrl} timeoutMs={config.apiTimeoutMs} queryClient={queryClient}>
          <RouterProvider router={r} />
        </ApiProvider>
      </AuthGate>
    </AuthProvider>
  );
}
