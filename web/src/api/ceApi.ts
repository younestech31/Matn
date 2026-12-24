import { bridgeAdapter, type MatnBridgeAdapter } from './bridge';
import type {
  CeLicenseInfo,
  CeMetaResponse,
  CeMethodName,
  CeParams,
  CeSecurityStatus,
  TafqeetResult,
} from './ceTypes';

/**
 * Single typed API gateway for React components.
 * Components must never import Qt globals or fetch('/api/ce') directly.
 */
export function createCeApi(adapter: MatnBridgeAdapter) {
  return {
    adapter,
    call<TResult = unknown>(method: CeMethodName, params?: CeParams): Promise<TResult> {
      return adapter.call<TResult>(method, params);
    },
    meta(): Promise<CeMetaResponse> {
      return adapter.call<CeMetaResponse>('meta', {});
    },
    securityStatus(): Promise<CeSecurityStatus> {
      return adapter.call<CeSecurityStatus>('security_status', {});
    },
    licenseStatus(): Promise<CeLicenseInfo> {
      return adapter.call<CeLicenseInfo>('license_status', {});
    },
    tafqeet(kind: string, value: string): Promise<TafqeetResult> {
      return adapter.call<TafqeetResult>('tafqeet', { kind, value });
    },
    downloadWorkingCopy(depotId: number, options?: { backupExternal?: boolean }): Promise<unknown> {
      return adapter.call('download_working_copy', {
        depot_id: depotId,
        backup_external: options?.backupExternal === true,
      });
    },
    saveGeneratedFile(generatedId: number) {
      return adapter.saveGeneratedFile(generatedId);
    },
  };
}

export type CeApiClient = ReturnType<typeof createCeApi>;
export const ceApi: CeApiClient = createCeApi(bridgeAdapter);

export const ceQueryKeys = {
  all: ['ce'] as const,
  meta: () => ['ce', 'meta'] as const,
  securityStatus: () => ['ce', 'security_status'] as const,
  licenseStatus: () => ['ce', 'license_status'] as const,
  dashboard: () => ['ce', 'dashboard'] as const,
  depots: (query: string) => ['ce', 'search_depots', query] as const,
  depotDetail: (depotId: number) => ['ce', 'depot_detail', depotId] as const,
  models: () => ['ce', 'modeles_list'] as const,
  settings: () => ['ce', 'settings'] as const,
};
