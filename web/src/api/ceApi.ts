import { bridgeAdapter, type MatnBridgeAdapter } from './bridge';
import type {
  CeCreateDepotParams,
  CeCreateDepotResult,
  CeDashboardResponse,
  CeDepotDetailResponse,
  CeLicenseInfo,
  CeLoadDemoResult,
  CeLogFollowupParams,
  CeLogFollowupResult,
  CeMarkdownStatsResult,
  CeMetaResponse,
  CeMethodName,
  CeModeleCreateParams,
  CeModeleDeleteResult,
  CeModeleDetail,
  CeModeleMutationResult,
  CeModelesListParams,
  CeModelesListResponse,
  CeModeleUpdateParams,
  CeParams,
  CeSearchDepotsParams,
  CeSearchDepotsResponse,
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
    dashboard(limit = 15): Promise<CeDashboardResponse> {
      return adapter.call<CeDashboardResponse>('dashboard', { limit });
    },
    loadDemoData(): Promise<CeLoadDemoResult> {
      return adapter.call<CeLoadDemoResult>('load_demo_data', {});
    },
    searchDepots(params: CeSearchDepotsParams = {}): Promise<CeSearchDepotsResponse> {
      return adapter.call<CeSearchDepotsResponse>('search_depots', {
        query: params.query ?? '',
        state: params.state ?? '',
        only_missing: params.only_missing === true,
        limit: params.limit ?? 200,
      });
    },
    depotDetail(depotId: number): Promise<CeDepotDetailResponse> {
      return adapter.call<CeDepotDetailResponse>('depot_detail', { depot_id: depotId });
    },
    logFollowup(params: CeLogFollowupParams): Promise<CeLogFollowupResult> {
      return adapter.call<CeLogFollowupResult>('log_followup', {
        depot_id: params.depot_id,
        kind: params.kind,
        contact: params.contact,
        note: params.note,
        next_action_at: params.next_action_at,
        channel: params.channel,
        ...(params.outcome ? { outcome: params.outcome } : {}),
      });
    },
    modelsList(params: CeModelesListParams = {}): Promise<CeModelesListResponse> {
      return adapter.call<CeModelesListResponse>('modeles_list', {
        query: params.query ?? '',
        type_label: params.type_label ?? '',
      });
    },
    modeleGet(modeleId: number): Promise<CeModeleDetail> {
      return adapter.call<CeModeleDetail>('modele_get', { modele_id: modeleId });
    },
    modeleCreate(params: CeModeleCreateParams): Promise<CeModeleMutationResult> {
      return adapter.call<CeModeleMutationResult>('modele_create', {
        type_label: params.type_label,
        label: params.label,
        markdown: params.markdown,
        ...(params.direction ? { direction: params.direction } : {}),
      });
    },
    modeleUpdate(params: CeModeleUpdateParams): Promise<CeModeleMutationResult> {
      return adapter.call<CeModeleMutationResult>('modele_update', {
        modele_id: params.modele_id,
        ...(params.label !== undefined ? { label: params.label } : {}),
        ...(params.type_label !== undefined ? { type_label: params.type_label } : {}),
        ...(params.markdown !== undefined ? { markdown: params.markdown } : {}),
      });
    },
    modeleDuplicate(modeleId: number, newLabel = ''): Promise<CeModeleMutationResult> {
      return adapter.call<CeModeleMutationResult>('modele_duplicate', {
        modele_id: modeleId,
        ...(newLabel ? { new_label: newLabel } : {}),
      });
    },
    modeleDelete(modeleId: number): Promise<CeModeleDeleteResult> {
      return adapter.call<CeModeleDeleteResult>('modele_delete', { modele_id: modeleId });
    },
    markdownStats(markdown: string): Promise<CeMarkdownStatsResult> {
      return adapter.call<CeMarkdownStatsResult>('markdown_stats', { markdown });
    },
    createDepot(params: CeCreateDepotParams): Promise<CeCreateDepotResult> {
      return adapter.call<CeCreateDepotResult>('create_depot', {
        party1: params.party1,
        party2: params.party2,
        type_label: params.type_label,
        declared_value: params.declared_value,
        phone1: params.phone1,
        phone2: params.phone2,
        note: params.note,
      });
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
  dashboard: (limit = 15) => ['ce', 'dashboard', limit] as const,
  depotsAll: () => ['ce', 'search_depots'] as const,
  depots: (query: string, state = '', onlyMissing = false, limit = 200) =>
    ['ce', 'search_depots', query, state, onlyMissing, limit] as const,
  depotDetail: (depotId: number) => ['ce', 'depot_detail', depotId] as const,
  modelsAll: () => ['ce', 'modeles_list'] as const,
  models: (query = '', typeLabel = '') => ['ce', 'modeles_list', query, typeLabel] as const,
  settings: () => ['ce', 'settings'] as const,
};
