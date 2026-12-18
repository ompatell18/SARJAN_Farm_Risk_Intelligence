import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { useAuth } from '../auth/AuthProvider';
import { ApiClient } from './client';
import { endpoints, type Endpoints } from './endpoints';
import { ApiError } from './errors';

const ApiContext = createContext<Endpoints | null>(null);

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // never retry client errors (401/403/404/409/422); retry once for network or server failures
        retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 1,
      },
      mutations: { retry: false },
    },
  });
}

export function ApiProvider({ baseUrl, timeoutMs, queryClient, children }: {
  baseUrl: string;
  timeoutMs: number;
  queryClient?: QueryClient;
  children: ReactNode;
}) {
  const { tokens } = useAuth();
  const api = useMemo(() => endpoints(new ApiClient({ baseUrl, timeoutMs, tokens })), [baseUrl, timeoutMs, tokens]);
  const [qc] = useState(() => queryClient ?? createQueryClient());
  return (
    <QueryClientProvider client={qc}>
      <ApiContext.Provider value={api}>{children}</ApiContext.Provider>
    </QueryClientProvider>
  );
}

export function useApi(): Endpoints {
  const ctx = useContext(ApiContext);
  if (!ctx) throw new Error('useApi must be used inside <ApiProvider>');
  return ctx;
}
