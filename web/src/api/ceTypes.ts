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
  license_id?: string;
  office_name?: string;
  max_devices?: number;
  expires_at?: string | null;
  error?: string | null;
  [key: string]: unknown;
}

export interface CeStateMeta {
  key: string;
  label: string;
  [key: string]: unknown;
}

export interface CeSigningRuleMeta {
  key: string;
  label: string;
}

export interface CeKeyLabelItem {
  key: string;
  label: string;
}

export interface CeMetaResponse {
  contract: CeContractInfo;
  states: CeStateMeta[];
  act_types?: string[];
  signing_rules?: CeSigningRuleMeta[];
  variable_types?: CeKeyLabelItem[];
  grammar_roles?: CeKeyLabelItem[];
  party_kinds?: CeKeyLabelItem[];
  modeles?: ReadonlyArray<Record<string, unknown>>;
  license?: CeLicenseInfo;
  office_ready?: boolean;
  [key: string]: unknown;
}

export interface CeSecurityStatus {
  enabled?: boolean;
  unlocked?: boolean;
  locked?: boolean;
  idle_lock_minutes?: number;
  encryption?: CeEncryptionStatus;
  automatic?: string;
  auto_managed?: boolean;
  recovery_pending?: boolean;
  allow_plaintext?: boolean;
  can_setup_encryption?: boolean;
  strong_crypto?: boolean;
  [key: string]: unknown;
}

export interface CeIdentityStatus {
  complete?: boolean;
  missing?: string[];
  name_ar?: string;
  name_fr?: string;
  wilaya?: string;
}

export interface CeWorkQueueCounts {
  approve?: number;
  index?: number;
  missing?: number;
  draft?: number;
  deliver?: number;
  archive?: number;
  [key: string]: number | undefined;
}

export interface CeWorkQueueItem {
  depot_id: number;
  ref_no: string | number;
  party1?: string;
  party2?: string;
  state: string;
  state_label: string;
  kind?: string;
  action: string;
  reason: string;
  age_days?: number;
  stale?: boolean;
  priority?: number;
}

export interface CeWorkQueue {
  items: CeWorkQueueItem[];
  total: number;
  counts: CeWorkQueueCounts;
  labels?: Record<string, string>;
}

export interface CeWorkingCopyStatus {
  up_to_date?: boolean;
  reason?: string;
  downloaded_fingerprint?: string;
}

export interface CeApprovalQueueRow {
  depot_id: number;
  ref_no: string | number;
  party1?: string;
  party2?: string;
  type_label?: string;
  received_at?: string;
  revision?: number;
  approvable?: boolean;
  needs_working_copy?: boolean;
  working_copy?: CeWorkingCopyStatus;
  /** Legacy alias kept optional if an older bridge payload sends it. */
  working_copy_up_to_date?: boolean;
  blocking?: string[];
  warnings?: number;
}

export interface CeApprovalQueue {
  rows: CeApprovalQueueRow[];
  count: number;
  ready?: number;
}

export interface CeDraftReadyItem {
  depot_id: number;
  ref_no?: string | number;
  party1?: string;
  party2?: string;
  headline?: string;
}

export interface CeComplianceItem {
  acte_id: number;
  repertoire?: string;
  act_date?: string;
  days_elapsed?: number;
  registered?: boolean;
  published?: boolean;
  at_risk?: boolean;
  window_days?: number;
  remaining?: number;
}

export interface CeComplianceStatus {
  window_days?: number;
  at_risk?: CeComplianceItem[];
  items?: CeComplianceItem[];
}

export interface CeReceptionOverview {
  total: number;
  with_missing: number;
  stale: number;
  stale_days?: number;
  by_state?: Record<string, number>;
}

export interface CeParityReport {
  observed_rows?: number;
  official_files?: number;
  installed?: number;
  all_identical?: boolean;
  downloadable_urls?: number;
  no_file_in_reference?: number;
  reconciliation?: string;
}

export interface CeAuditStatus {
  ok: boolean;
  message?: string;
}

export interface CeNumberingStatus {
  ok: boolean;
  chained?: number;
  breaks?: ReadonlyArray<Record<string, unknown>>;
  gaps?: ReadonlyArray<Record<string, unknown>>;
}

export interface CeDepotSummary {
  id: number;
  ref_no?: string | number;
  party1?: string;
  party2?: string;
  state?: string;
}

export interface CeDashboardResponse {
  work_queue?: CeWorkQueue;
  approval_queue?: CeApprovalQueue;
  drafts_ready?: CeDraftReadyItem[];
  compliance?: CeComplianceStatus;
  reception?: CeReceptionOverview;
  parity?: CeParityReport;
  modeles_count?: number;
  audit?: CeAuditStatus;
  numbering?: CeNumberingStatus;
  identity?: CeIdentityStatus;
  depots?: CeDepotSummary[];
}

export interface CeLoadDemoResult {
  depot_id: number;
  dashboard?: CeDashboardResponse;
}

export interface CeCreateDepotParams {
  party1: string;
  party2: string;
  type_label: string;
  declared_value: number;
  phone1: string;
  phone2: string;
  note: string;
}

export interface CeCreateDepotResult {
  depot_id: number;
  view?: {
    depot?: {
      id?: number;
      ref_no?: string | number;
    };
  };
}

export interface CeActeSummary {
  id: number;
  repertoire?: string;
  num?: number;
  year?: number;
  act_date?: string;
}

export interface CeDocsCompleteness {
  status?: 'user_confirmed' | 'has_attachments' | 'none' | string;
  label?: string;
  user_confirmed?: boolean;
  attached_count?: number;
  total_expected?: number;
  docs_enforced?: boolean;
  missing_documents?: string[];
  requiredMissingLabels?: string[];
  blocking?: boolean;
}

export interface CeDepotListRow {
  id: number;
  ref_no: string | number;
  year?: number;
  party1?: string;
  party2?: string;
  type_acte_id?: number;
  type_label?: string;
  declared_value?: number | string | null;
  received_at?: string;
  state: string;
  state_label: string;
  missing?: string[];
  missing_count?: number;
  docs_completeness?: CeDocsCompleteness;
  acte?: CeActeSummary | null;
}

export interface CeSearchDepotsParams {
  query?: string;
  state?: string;
  only_missing?: boolean;
  limit?: number;
}

export interface CeSearchDepotsResponse {
  rows: CeDepotListRow[];
  overview?: CeReceptionOverview;
  reminders?: ReadonlyArray<Record<string, unknown>>;
}

export type CeFollowupKind = 'call' | 'visit' | 'sms' | 'note';

export interface CeFollowupItem {
  id?: number;
  depot_id?: number;
  kind: string;
  channel?: string;
  contact?: string;
  outcome?: string;
  note?: string;
  next_action_at?: string;
  created_at?: string;
}

export interface CeDepotDetailRecord {
  id: number;
  ref_no: string | number;
  year?: number;
  party1?: string;
  party2?: string;
  state: string;
  type_acte_id?: number;
  is_approved?: boolean | number;
  is_indexed?: boolean | number;
  signing_date_rule?: string;
}

export type CeClauseAlign = 'right' | 'justify' | 'center' | 'left';

export interface CeClauseSegment {
  type: 'text' | 'strong' | 'ref' | 'variable' | string;
  text?: string;
  name?: string;
  raw?: string;
  value?: string;
  tafqeet_kind?: string;
}

export interface CeClause {
  position: number;
  title: string;
  body: string;
  segments?: CeClauseSegment[];
}

export interface CeVariable {
  name: string;
  vtype: string;
  value: string;
  occurrences: number;
  clauses?: number[];
}

export interface CeValidationErrorItem {
  name: string;
  vtype?: string;
  reason: string;
  field?: string;
  message: string;
}

export interface CeVariableValidation {
  errors: CeValidationErrorItem[];
  warnings?: Array<{ message: string; [key: string]: unknown }>;
  ok: boolean;
}

export interface CeReadinessIssue {
  field?: string;
  name?: string;
  code?: string;
  message: string;
}

export interface CeReadiness {
  ok: boolean;
  approvable: boolean;
  blocking: CeReadinessIssue[];
  warnings: CeReadinessIssue[];
  headline: string;
}

export interface CeTransition {
  source: string;
  target: string;
  target_label?: string;
  label: string;
  ok: boolean;
  reasons: string[];
  warnings?: string[];
}

export interface CeWorkingCopyInfo {
  up_to_date?: boolean;
  downloaded?: boolean;
  stale?: boolean;
  status?: 'externally_modified' | 'missing' | string;
  reason?: string;
  filename?: string;
  file_bytes?: number;
  abs_path?: string;
  working_copy_docx_sha?: string;
  downloaded_fingerprint?: string;
  current_fingerprint?: string;
  last_generated_at?: string;
  working_copy_at?: string;
  exists_on_disk?: boolean;
}

export interface CeSigningDateItem {
  seq?: number;
  signed_at: string;
  party_label?: string;
  note?: string;
  is_designated?: boolean | number;
}

export interface CeSigningInfo {
  date?: string;
  rule?: string;
  rule_label?: string;
  override_rule?: string;
  office_default_rule?: string;
  dates?: CeSigningDateItem[];
}

export interface CeClauseRule {
  var?: string;
  op?: string;
  value?: string;
}

export interface CePartyBinding {
  var_name: string;
  display_value: string;
  role_label?: string;
  party_version?: number;
}

export interface CeDocumentRow {
  label: string;
  stored_uuid?: string;
  original_name?: string;
  bytes?: number;
  sha256?: string;
}

export interface CeGeneratedFileRow {
  id: number;
  doc_type?: string;
  mode?: string;
  original_name?: string;
  sha256?: string;
  bytes?: number;
}

export interface CeIntegrationRow {
  id?: number;
  kind: 'registration' | 'publication' | string;
  ref_no: string;
  ref_date?: string;
  office_name?: string;
}

export interface CeDeliveryRow {
  id: number;
  doc_kind: string;
  recipient: string;
  delivered_at?: string;
}

export interface CeArchiveRow {
  id?: number;
  [key: string]: unknown;
}

export interface CeRevisionItem {
  revision_no: number;
  current?: boolean;
  frozen?: boolean;
  reason?: string;
  attestation?: string;
  docx_sha?: string;
}

export interface CeSnapshotItem {
  revision: number;
  current?: boolean;
  reason?: string;
  created_at?: string;
  chars?: number;
}

export interface CeTimelineItem {
  label: string;
  detail?: string;
  at?: string;
}

export interface CeExportTemplateOption {
  key: string;
  label: string;
  group?: string;
  doc_type?: string;
}

export interface CeDraftRecord {
  id: number;
  revision_no?: number;
  markdown: string;
  frozen?: boolean | number;
}

export interface CeDepotDetailResponse {
  depot: CeDepotDetailRecord;
  type?: { id?: number; label_ar?: string };
  acte?: CeActeSummary | null;
  draft?: CeDraftRecord | null;
  clauses?: CeClause[];
  variables?: CeVariable[];
  warnings?: string[];
  excluded?: number[];
  manual_excluded?: number[];
  rule_hidden?: number[];
  clause_meta?: Record<string, { align?: CeClauseAlign }>;
  clause_rules?: Record<string, CeClauseRule>;
  party_bindings?: Record<string, CePartyBinding>;
  readiness?: CeReadiness | null;
  validation?: CeVariableValidation | null;
  transitions?: CeTransition[];
  working_copy?: CeWorkingCopyInfo;
  signing?: CeSigningInfo;
  signing_dates?: CeSigningDateItem[];
  documents?: CeDocumentRow[];
  missing_documents?: string[];
  requiredMissingLabels?: string[];
  docs_completeness?: CeDocsCompleteness;
  attestation?: { number?: string; docx_sha?: string; [key: string]: unknown } | null;
  files?: CeGeneratedFileRow[];
  integrations?: CeIntegrationRow[];
  deliveries?: CeDeliveryRow[];
  archives?: CeArchiveRow[];
  revisions?: CeRevisionItem[];
  snapshots?: CeSnapshotItem[];
  timeline?: CeTimelineItem[];
  export_templates?: CeExportTemplateOption[];
  modeles?: CeModeleSummary[];
  state_label?: string;
  followups?: CeFollowupItem[];
  [key: string]: unknown;
}

export interface CeVarOccurrenceItem {
  clause_pos: number;
  clause_title: string;
  snippet: string;
}

export interface CeSnapshotDiffItem {
  title: string;
  status: 'added' | 'modified' | 'removed' | string;
  before?: string;
  after?: string;
}

export interface CeSnapshotDiffResult {
  summary: { added: number; modified: number; removed: number };
  items: CeSnapshotDiffItem[];
}

export interface CeGrammarComputeResult {
  word: string;
  phrase: string;
}

export interface CeLinguistSuggestion {
  id: string;
  title: string;
  reason: string;
  clause_pos: number;
  sensitive?: boolean;
  applicable?: boolean;
}

export interface CeLinguistReport {
  count: number;
  applicable_count: number;
  sensitive_count: number;
  suggestions: CeLinguistSuggestion[];
}

export interface CePartyMember {
  name: string;
  identifier?: string;
  share?: string;
}

export interface CePartyRepresentative {
  name?: string;
  role?: string;
  basis?: string;
}

export interface CePartyRecord {
  id: string;
  kind: 'individual' | 'group' | 'entity' | string;
  name: string;
  identifier?: string;
  capacity?: string;
  address?: string;
  version?: number;
  summary?: string;
  members?: CePartyMember[];
  representative?: CePartyRepresentative | null;
}

export interface CeDocxImportPreview {
  filename: string;
  clause_count: number;
  markdown: string;
  warnings: string[];
  diff: CeSnapshotDiffResult;
}

export interface CeClauseLibraryRow {
  title: string;
  body: string;
}

export interface CeWorkingCopySaveResult {
  file?: {
    action?: 'reused' | 'updated' | 'created' | string;
    backup_path?: string;
    [key: string]: unknown;
  };
  view?: CeDepotDetailResponse;
}

export interface CeExportResult {
  file: {
    id: number;
    faithful?: boolean;
    note?: string;
    [key: string]: unknown;
  };
  view?: CeDepotDetailResponse;
}

export interface CeDeliveryReceiptResult {
  file_id?: number;
  filename?: string;
  receipt?: {
    reprint?: boolean;
    print_no?: number;
    [key: string]: unknown;
  };
  view?: CeDepotDetailResponse;
}

export interface CeReceiptHistoryRow {
  print_no: number;
  reprint?: boolean;
  at?: string;
  bytes?: number;
  sha256?: string;
}

export interface CeDepotTemplateReport {
  missing_in_context?: string[];
  unused_tokens?: string[];
  structure_problems?: string[];
}

export interface CeLogFollowupParams {
  depot_id: number;
  kind: CeFollowupKind;
  contact: string;
  note: string;
  next_action_at: string;
  channel: string;
  outcome?: string;
}

export interface CeLogFollowupResult {
  followup_id: number;
  view?: CeDepotDetailResponse;
}

export interface CeModeleSummary {
  id: number;
  label: string;
  type_acte_id?: number | null;
  type_label: string;
  direction?: string;
  source?: 'local' | 'default' | string;
  created_at?: string;
  clause_count?: number;
  variable_count?: number;
  variables?: string[];
  drafts_count?: number;
  markdown?: string;
}

export interface CeModeleClause {
  position?: number;
  title?: string;
  body?: string;
  [key: string]: unknown;
}

export interface CeModeleDetail extends CeModeleSummary {
  markdown: string;
  clauses?: CeModeleClause[];
}

export interface CeModelesListParams {
  query?: string;
  type_label?: string;
}

export interface CeModelesListResponse {
  rows: CeModeleSummary[];
}

export interface CeModeleCreateParams {
  type_label: string;
  label: string;
  markdown: string;
  direction?: string;
}

export interface CeModeleUpdateParams {
  modele_id: number;
  label?: string;
  type_label?: string;
  markdown?: string;
}

export interface CeModeleMutationResult {
  modele: CeModeleDetail;
  modeles: CeModeleSummary[];
}

export interface CeModeleDeleteResult {
  modeles: CeModeleSummary[];
}

export interface CeMarkdownStatsResult {
  clause_count: number;
  variable_count: number;
  variables?: string[];
}

export interface CeOfficeIdentity {
  name_ar: string;
  name_fr: string;
  addr_ar: string;
  addr_fr: string;
  wilaya: string;
  baladia: string;
  tasjil_office: string;
  tel: string;
  fax: string;
  mail: string;
  num_pattern?: string;
  num_pad?: string | number;
}

export interface CeFollowupSettings {
  stale_days: number;
  reminder_days: number;
  channel: string;
}

export interface CeEncryptionStatus {
  configured?: boolean;
  unlocked?: boolean;
  [key: string]: unknown;
}

export interface CeHealthCheckItem {
  label: string;
  detail?: string;
  status: 'ok' | string;
}

export interface CeHealthStatus {
  checks?: CeHealthCheckItem[];
  [key: string]: unknown;
}

export interface CePiiInventory {
  plaintext_values?: number;
  [key: string]: unknown;
}

export interface CeSystemInfo {
  db_bytes?: number;
  [key: string]: unknown;
}

export interface CeAuditEntry {
  id: number;
  at?: string;
  actor?: string;
  action?: string;
  detail?: string;
  req_ref?: string;
}

export interface CeRequiredDoc {
  id: number;
  label: string;
  mandatory: boolean;
}

export interface CeDocsPolicy {
  type_label: string;
  enforce_before_index: boolean;
  required_docs: CeRequiredDoc[];
}

export interface CeSettingsResponse {
  office: CeOfficeIdentity;
  identity: CeIdentityStatus;
  followup_settings: CeFollowupSettings;
  signing_date_rule?: string;
  system: CeSystemInfo;
  encryption: CeEncryptionStatus;
  auto_vault?: string;
  auto_managed?: boolean;
  idle_lock_minutes?: number;
  health?: CeHealthStatus;
  pii_inventory?: CePiiInventory;
  audit?: CeAuditStatus;
  audit_entries?: CeAuditEntry[];
  numbering?: CeNumberingStatus;
  limits?: Record<string, unknown>;
  modeles?: CeModeleSummary[];
  license: CeLicenseInfo;
  docs_policies: CeDocsPolicy[];
}

export interface CeStagedFileResult {
  saved?: boolean;
  filename?: string;
  bytes?: number;
  sha256?: string;
  staged_rel?: string;
  abs_path?: string;
  key?: string;
}

export interface CeExportActivationRequestResult {
  request?: Record<string, unknown>;
  request_file?: CeStagedFileResult;
}

export interface CeDeactivateLicenseResult {
  receipt_file?: CeStagedFileResult;
  [key: string]: unknown;
}

export interface CeDocsPolicyMutationResult {
  rows: CeDocsPolicy[];
}

export interface CeSecurityMutationResult {
  unlocked?: boolean;
  idle_lock_minutes?: number;
  result?: unknown;
  security?: CeSecurityStatus;
}

export interface CeLibraryRow {
  key: string;
  label: string;
  group: string;
  doc_type?: string;
  reference_path?: string;
  note?: string;
  status: string;
  sha256?: string;
  bytes?: number;
  default_available?: boolean;
  office_state?: 'active' | 'damaged' | string;
  office_imported_at?: string | null;
}

export interface CeLibraryResponse {
  parity?: CeParityReport;
  rows: CeLibraryRow[];
}

export interface CeTemplateImportResult {
  warnings?: string[];
  label?: string;
  [key: string]: unknown;
}

export interface CeBackupCreateResult {
  filename?: string;
  mime?: string;
  bytes: number;
  sha256?: string;
  staged_rel?: string;
  abs_path?: string;
  saved?: boolean;
  info?: {
    encrypted?: boolean;
    warning?: string;
  };
}

export interface CeBackupVerifyResult {
  ok: boolean;
  bytes: number;
  sha256: string;
  entries: number;
  report?: Record<string, unknown>;
}

export interface CeBackupRestoreCheckResult {
  ok: boolean;
  report?: {
    files?: number;
    [key: string]: unknown;
  };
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
  normalized?: string;
  words?: string;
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
