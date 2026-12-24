import { QueryClient } from '@tanstack/react-query';

/**
 * Shared TanStack Query configuration tuned for SerialBridgeWorker:
 *  - Deduplicates identical concurrent RPC calls.
 *  - Avoids aggressive retries or focus refetches on a local desktop engine.
 *  - Keeps staleTime conservative so approval/working-copy state is never falsely cached.
 */
export function createMatnQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: 0,
        refetchOnWindowFocus: false,
        refetchOnReconnect: false,
        staleTime: 0,
      },
      mutations: {
        retry: 0,
      },
    },
  });
}
