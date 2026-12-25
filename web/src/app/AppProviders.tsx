import { QueryClientProvider, type QueryClient } from '@tanstack/react-query';
import { createContext, useContext, useMemo, type ReactNode } from 'react';
import { ceApi, type CeApiClient } from '../api/ceApi';
import { createMatnQueryClient } from '../api/queryClient';
import { AppStateProvider } from '../state/appState';
import { SessionProvider } from '../state/sessionState';
import { ToastProvider } from '../components/ToastProvider';

const CeApiContext = createContext<CeApiClient>(ceApi);

export function useCeApi(): CeApiClient {
  return useContext(CeApiContext);
}

export interface AppProvidersProps {
  api?: CeApiClient;
  queryClient?: QueryClient;
  children: ReactNode;
}

export function AppProviders({ api = ceApi, queryClient, children }: AppProvidersProps) {
  const client = useMemo(() => queryClient ?? createMatnQueryClient(), [queryClient]);
  return (
    <ToastProvider>
      <CeApiContext.Provider value={api}>
        <QueryClientProvider client={client}>
          <AppStateProvider>
            <SessionProvider adapter={api.adapter}>{children}</SessionProvider>
          </AppStateProvider>
        </QueryClientProvider>
      </CeApiContext.Provider>
    </ToastProvider>
  );
}
