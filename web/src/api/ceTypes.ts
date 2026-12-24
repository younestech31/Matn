/**
 * Shared TypeScript contracts for Matn's Python BridgeDispatcher (API v1.0).
 * These types describe engine responses and commands only; business logic,
 * validation, drafting syntax, tafqeet, and file I/O remain strictly in Python.
 */

export const CE_API_VERSION = '1.0' as const;

export const CE_ALLOWED_METHODS = [
  'meta',
  'dashboard',
  'load_demo_data',
  'search_depots',
  'create_depot',
  'mark_document',
  'attach_document',
  'detach_document',
  'set_docs_complete',
  'log_followup',
  'index_acte',
  'depot_detail',
  'start_draft',
  'save_draft',
  'preview_draft_text',
  'set_variable',
  'set_exclusions',
  'clause_add',
  'clause_update',
  'insert_variable',
  'append_grammar_phrase',
  'clause_duplicate',
  'clause_delete',
  'clause_move',
  'clause_set_meta',
  'clause_set_rule',
  'var_rename',
  'var_remove',
  'var_occurrences',
  'snapshot_view',
  'snapshot_diff',
  'restore_snapshot',
  'grammar_compute',
  'tafqeet',
  'linguist_analyze',
  'linguist_apply',
  'parties_list',
  'party_save',
  'party_delete',
  'party_bind',
  'party_unbind',
  'docx_import_preview',
  'docx_import_apply',
  'modeles_list',
  'modele_get',
  'modele_create',
  'modele_update',
  'modele_duplicate',
  'modele_save',
  'modele_delete',
  'search_clauses',
  'backup_create',
  'backup_verify',
  'backup_restore_check',
  'audit_export',
  'advance',
  'draft_readiness',
  'approval_queue',
  'working_copy_status',
  'download_working_copy',
  'save_working_copy',
  'open_working_copy',
  'reveal_working_copy',
  'get_generated_file_location',
  'inventory_legacy_working_files',
  'signing_dates',
  'set_signing_dates',
  'set_signing_date_rule',
  'approve',
  'open_new_revision',
  'preview_report',
  'export_document',
  'export_pdf',
  'delivery_receipt',
  'receipt_history',
  'template_report_for_depot',
  'download_file',
  'record_registration',
  'record_publication',
  'deliver',
  'archive_package',
  'library',
  'install_library',
  'template_report',
  'settings',
  'save_office_identity',
  'set_followup_settings',
  'health_check',
  'compliance_status',
  'drafts_ready',
  'security_status',
  'set_idle_lock',
  'setup_encryption',
  'unlock_encryption',
  'lock_encryption',
  'rotate_passphrase',
  'auto_recovery_code',
  'ack_auto_recovery',
  'license_status',
  'export_activation_request',
  'activate_license',
  'activate_license_file',
  'deactivate_license',
  'save_generated_file',
  'markdown_stats',
  'docs_policy_list',
  'set_type_docs_policy',
  'save_required_document',
  'delete_required_document',
  'import_office_template',
  'restore_default_template',
  'download_default_template',
  'download_office_template',
] as const;

export type CeMethodName = (typeof CE_ALLOWED_METHODS)[number];

export type CeParams = Record<string, unknown>;

export interface CeContractInfo {
  api_version: string;
  [key: string]: unknown;
}

export interface CeLicenseInfo {
  licensed?: boolean;
  enforced?: boolean;
  enforcement_paused?: boolean;
  status?: string;
  edition?: string;
  device_code?: string;
  device_id?: string;
  expires_at?: string | null;
  error?: string | null;
  [key: string]: unknown;
}

export interface CeStateMeta {
  key: string;
  label: string;
  [key: string]: unknown;
}

export interface CeMetaResponse {
  contract: CeContractInfo;
  states: CeStateMeta[];
  license?: CeLicenseInfo;
  office_ready?: boolean;
  [key: string]: unknown;
}

export interface CeSecurityStatus {
  enabled?: boolean;
  unlocked?: boolean;
  idle_lock_minutes?: number;
  [key: string]: unknown;
}

export interface AuthStatusResponse {
  ok: boolean;
  required: boolean;
  authenticated: boolean;
  needsSetup: boolean;
  desktop?: boolean;
  demoMode?: boolean;
}

export interface AuthTokenResponse {
  ok: boolean;
  token: string;
}

export interface PickedFileResult {
  source_path: string;
  filename: string;
  bytes?: number;
}

export interface GeneratedFileLocation {
  original_name?: string;
  [key: string]: unknown;
}

export interface SaveGeneratedFileResult {
  cancelled?: boolean;
  staged_rel?: string;
  [key: string]: unknown;
}

export interface TafqeetResult {
  text: string;
  [key: string]: unknown;
}

export interface BridgeEnvelope<TResult = unknown> {
  ok: boolean;
  api_version?: string;
  result?: TResult;
  error?: string;
  code?: string;
  kind?: string;
}

export type BridgeTransportKind = 'qwebchannel' | 'http';

export interface QtBridgeObject {
  responseReady?: {
    connect(handler: (requestId: string, rawJson: string) => void): void;
  };
  invokeAsync?: (requestId: string, payloadJson: string) => void;
  pollAsyncResponse?: (requestId: string, callback: (rawJson: string) => void) => void;
  invoke?: (payloadJson: string, callback: (rawJson: string) => void) => void;
  pickOpenFile?: (caption: string, filter: string, callback: (path: string) => void) => void;
  pickSaveFile?: (suggestedName: string, filter: string, callback: (path: string) => void) => void;
}

export interface QtGlobalHost {
  qt?: {
    webChannelTransport?: unknown;
  };
  QWebChannel?: new (
    transport: unknown,
    callback: (channel: { objects?: { ceBridge?: QtBridgeObject } }) => void,
  ) => unknown;
}
