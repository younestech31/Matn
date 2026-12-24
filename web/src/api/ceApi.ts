import { bridgeAdapter, type MatnBridgeAdapter } from './bridge';
import type {
  CeBackupCreateResult,
  CeBackupRestoreCheckResult,
  CeBackupVerifyResult,
  CeClauseAlign,
  CeClauseLibraryRow,
  CeCreateDepotParams,
  CeCreateDepotResult,
  CeDashboardResponse,
  CeDeactivateLicenseResult,
  CeDeliveryReceiptResult,
  CeDepotDetailResponse,
  CeDepotTemplateReport,
  CeDocsPolicyMutationResult,
  CeDocxImportPreview,
  CeExportActivationRequestResult,
  CeExportResult,
  CeFollowupSettings,
  CeGrammarComputeResult,
  CeHealthStatus,
  CeIdentityStatus,
  CeLibraryResponse,
  CeLicenseInfo,
  CeLinguistReport,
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
  CeOfficeIdentity,
  CeParams,
  CePartyRecord,
  CePiiInventory,
  CeReceiptHistoryRow,
  CeSearchDepotsParams,
  CeSearchDepotsResponse,
  CeSecurityMutationResult,
  CeSecurityStatus,
  CeSettingsResponse,
  CeSigningDateItem,
  CeSnapshotDiffResult,
  CeStagedFileResult,
  CeTemplateImportResult,
  CeVarOccurrenceItem,
  CeWorkingCopySaveResult,
  TafqeetResult,
} from './ceTypes';

export function normalizeDepotDetail(detail: CeDepotDetailResponse): CeDepotDetailResponse {
  const missingList = detail.missing_documents ?? detail.docs_completeness?.missing_documents ?? [];
  return {
    ...detail,
    requiredMissingLabels: detail.requiredMissingLabels ?? detail.missing_documents ?? [],
    docs_completeness: detail.docs_completeness
      ? {
          ...detail.docs_completeness,
          requiredMissingLabels: detail.docs_completeness.requiredMissingLabels ?? missingList,
        }
      : detail.docs_completeness,
  };
}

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
    async depotDetail(depotId: number): Promise<CeDepotDetailResponse> {
      const res = await adapter.call<CeDepotDetailResponse>('depot_detail', { depot_id: depotId });
      return normalizeDepotDetail(res);
    },
    startDraft(params: { depot_id: number; modele_id?: number; markdown?: string }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('start_draft', {
          depot_id: params.depot_id,
          ...(params.modele_id != null ? { modele_id: params.modele_id } : {}),
          ...(params.markdown !== undefined ? { markdown: params.markdown } : {}),
        })
        .then(normalizeDepotDetail);
    },
    saveDraft(depotId: number, markdown: string, reason = 'حفظ من المحرر'): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('save_draft', { depot_id: depotId, markdown, reason })
        .then(normalizeDepotDetail);
    },
    previewDraftText(params: {
      depot_id: number;
      markdown: string;
      values?: Record<string, string>;
    }): Promise<{ text: string }> {
      return adapter.call<{ text: string }>('preview_draft_text', {
        depot_id: params.depot_id,
        markdown: params.markdown,
        ...(params.values ? { values: params.values } : {}),
      });
    },
    setVariable(params: {
      depot_id: number;
      name: string;
      value: string;
      vtype?: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('set_variable', {
          depot_id: params.depot_id,
          name: params.name,
          value: params.value,
          ...(params.vtype !== undefined ? { vtype: params.vtype } : {}),
        })
        .then(normalizeDepotDetail);
    },
    setExclusions(depotId: number, positions: number[]): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('set_exclusions', { depot_id: depotId, positions })
        .then(normalizeDepotDetail);
    },
    clauseAdd(params: {
      depot_id: number;
      title: string;
      body: string;
      after_pos?: number | null;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_add', {
          depot_id: params.depot_id,
          title: params.title,
          body: params.body,
          ...(params.after_pos !== undefined ? { after_pos: params.after_pos } : {}),
        })
        .then(normalizeDepotDetail);
    },
    clauseUpdate(params: {
      depot_id: number;
      pos: number;
      title?: string;
      body?: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_update', {
          depot_id: params.depot_id,
          pos: params.pos,
          ...(params.title !== undefined ? { title: params.title } : {}),
          ...(params.body !== undefined ? { body: params.body } : {}),
        })
        .then(normalizeDepotDetail);
    },
    insertVariable(depotId: number, pos: number, name: string): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('insert_variable', { depot_id: depotId, pos, name })
        .then(normalizeDepotDetail);
    },
    appendGrammarPhrase(depotId: number, pos: number, phrase: string): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('append_grammar_phrase', { depot_id: depotId, pos, phrase })
        .then(normalizeDepotDetail);
    },
    clauseDuplicate(depotId: number, pos: number): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_duplicate', { depot_id: depotId, pos })
        .then(normalizeDepotDetail);
    },
    clauseDelete(depotId: number, pos: number): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_delete', { depot_id: depotId, pos })
        .then(normalizeDepotDetail);
    },
    clauseMove(depotId: number, fromPos: number, toPos: number): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_move', {
          depot_id: depotId,
          from_pos: fromPos,
          to_pos: toPos,
        })
        .then(normalizeDepotDetail);
    },
    clauseSetMeta(depotId: number, pos: number, align: CeClauseAlign): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_set_meta', { depot_id: depotId, pos, align })
        .then(normalizeDepotDetail);
    },
    clauseSetRule(params: {
      depot_id: number;
      pos: number;
      var: string;
      op: string;
      value: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('clause_set_rule', {
          depot_id: params.depot_id,
          pos: params.pos,
          var: params.var,
          op: params.op,
          value: params.value,
        })
        .then(normalizeDepotDetail);
    },
    varRename(
      depotId: number,
      oldName: string,
      newName: string,
    ): Promise<{ count: number; view?: CeDepotDetailResponse }> {
      return adapter.call('var_rename', { depot_id: depotId, old_name: oldName, new_name: newName });
    },
    varRemove(
      depotId: number,
      name: string,
      replaceWith = '',
    ): Promise<{ count: number; view?: CeDepotDetailResponse }> {
      return adapter.call('var_remove', {
        depot_id: depotId,
        name,
        replace_with: replaceWith,
      });
    },
    varOccurrences(depotId: number, name: string): Promise<{ items: CeVarOccurrenceItem[] }> {
      return adapter.call('var_occurrences', { depot_id: depotId, name });
    },
    snapshotDiff(
      depotId: number,
      fromRev: number,
      toRev?: number,
    ): Promise<CeSnapshotDiffResult> {
      return adapter.call('snapshot_diff', {
        depot_id: depotId,
        from_rev: fromRev,
        ...(toRev !== undefined ? { to_rev: toRev } : {}),
      });
    },
    restoreSnapshot(depotId: number, revision: number): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('restore_snapshot', { depot_id: depotId, revision })
        .then(normalizeDepotDetail);
    },
    grammarCompute(params: {
      role_key: string;
      gender: string;
      count: string;
      grammatical_case: string;
      definite: boolean;
    }): Promise<CeGrammarComputeResult> {
      return adapter.call('grammar_compute', params);
    },
    linguistAnalyze(depotId: number): Promise<CeLinguistReport> {
      return adapter.call('linguist_analyze', { depot_id: depotId });
    },
    linguistApply(
      depotId: number,
      suggestionIds: string[],
      confirmedSensitive: boolean,
    ): Promise<{ applied: number; view?: CeDepotDetailResponse }> {
      return adapter.call('linguist_apply', {
        depot_id: depotId,
        suggestion_ids: suggestionIds,
        confirmed_sensitive: confirmedSensitive,
      });
    },
    partiesList(): Promise<{ rows: CePartyRecord[] }> {
      return adapter.call('parties_list', {});
    },
    partySave(
      payload: Record<string, unknown>,
      partyId?: string | null,
    ): Promise<{ party: CePartyRecord; rows: CePartyRecord[] }> {
      return adapter.call('party_save', {
        party_id: partyId ?? null,
        payload,
      });
    },
    partyDelete(partyId: string): Promise<{ rows: CePartyRecord[] }> {
      return adapter.call('party_delete', { party_id: partyId });
    },
    partyBind(params: {
      depot_id: number;
      party_id: string;
      var_name: string;
      role_label: string;
    }): Promise<{ binding?: unknown; view?: CeDepotDetailResponse }> {
      return adapter.call('party_bind', params);
    },
    partyUnbind(depotId: number, varName: string): Promise<{ view?: CeDepotDetailResponse }> {
      return adapter.call('party_unbind', { depot_id: depotId, var_name: varName });
    },
    docxImportPreview(params: {
      filename: string;
      source_path: string;
      depot_id?: number | null;
    }): Promise<CeDocxImportPreview> {
      return adapter.call('docx_import_preview', {
        filename: params.filename,
        source_path: params.source_path,
        ...(params.depot_id != null ? { depot_id: params.depot_id } : {}),
      });
    },
    docxImportApply(params: {
      depot_id: number;
      markdown: string;
      filename: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('docx_import_apply', params)
        .then(normalizeDepotDetail);
    },
    modeleSave(params: {
      depot_id: number;
      label: string;
      type_label: string;
    }): Promise<CeModeleMutationResult> {
      return adapter.call('modele_save', params);
    },
    searchClauses(query = '', limit = 40): Promise<{ rows: CeClauseLibraryRow[] }> {
      return adapter.call('search_clauses', { query, limit });
    },
    saveWorkingCopy(
      depotId: number,
      templateKey = 'acte',
      options?: { backupExternal?: boolean },
    ): Promise<CeWorkingCopySaveResult> {
      return adapter.call('save_working_copy', {
        depot_id: depotId,
        template_key: templateKey,
        backup_external: options?.backupExternal === true,
      });
    },
    openWorkingCopy(depotId: number, templateKey = 'acte'): Promise<unknown> {
      return adapter.call('open_working_copy', { depot_id: depotId, template_key: templateKey });
    },
    revealWorkingCopy(depotId: number, templateKey = 'acte'): Promise<unknown> {
      return adapter.call('reveal_working_copy', { depot_id: depotId, template_key: templateKey });
    },
    setSigningDates(params: {
      depot_id: number;
      items: CeSigningDateItem[];
      rule?: string;
    }): Promise<{ signing?: unknown; view?: CeDepotDetailResponse }> {
      return adapter.call('set_signing_dates', {
        depot_id: params.depot_id,
        items: params.items,
        ...(params.rule !== undefined ? { rule: params.rule } : {}),
      });
    },
    approve(params: {
      depot_id: number;
      signer: string;
      notes: string;
    }): Promise<{ approval?: unknown; view?: CeDepotDetailResponse }> {
      return adapter.call('approve', params);
    },
    openNewRevision(depotId: number, reason: string): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('open_new_revision', { depot_id: depotId, reason })
        .then(normalizeDepotDetail);
    },
    indexActe(depotId: number): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('index_acte', { depot_id: depotId })
        .then(normalizeDepotDetail);
    },
    advance(depotId: number, target: string): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('advance', { depot_id: depotId, target })
        .then(normalizeDepotDetail);
    },
    attachDocument(params: {
      depot_id: number;
      label: string;
      filename: string;
      source_path: string;
    }): Promise<{ attachment?: unknown; view?: CeDepotDetailResponse }> {
      return adapter.call('attach_document', params);
    },
    detachDocument(depotId: number, label: string): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('detach_document', { depot_id: depotId, label })
        .then(normalizeDepotDetail);
    },
    setDocsComplete(depotId: number, complete: boolean): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('set_docs_complete', { depot_id: depotId, complete })
        .then(normalizeDepotDetail);
    },
    exportDocument(depotId: number, templateKey: string): Promise<CeExportResult> {
      return adapter.call('export_document', { depot_id: depotId, template_key: templateKey });
    },
    exportPdf(depotId: number, generatedId: number): Promise<CeExportResult> {
      return adapter.call('export_pdf', { depot_id: depotId, generated_id: generatedId });
    },
    deliveryReceipt(
      depotId: number,
      deliveryId: number,
      asPdf: boolean,
    ): Promise<CeDeliveryReceiptResult> {
      return adapter.call('delivery_receipt', {
        depot_id: depotId,
        delivery_id: deliveryId,
        as_pdf: asPdf,
      });
    },
    receiptHistory(depotId: number, deliveryId: number): Promise<{ rows: CeReceiptHistoryRow[] }> {
      return adapter.call('receipt_history', { depot_id: depotId, delivery_id: deliveryId });
    },
    recordRegistration(params: {
      depot_id: number;
      ref_no: string;
      ref_date: string;
      office_name: string;
      tax: number;
      note: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('record_registration', params)
        .then(normalizeDepotDetail);
    },
    recordPublication(params: {
      depot_id: number;
      ref_no: string;
      ref_date: string;
      conservancy: string;
      tax: number;
      note: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('record_publication', params)
        .then(normalizeDepotDetail);
    },
    deliver(params: {
      depot_id: number;
      doc_kind: string;
      recipient: string;
      ref_no: string;
      note: string;
    }): Promise<CeDepotDetailResponse> {
      return adapter
        .call<CeDepotDetailResponse>('deliver', params)
        .then(normalizeDepotDetail);
    },
    archivePackage(depotId: number): Promise<{ archive?: unknown; view?: CeDepotDetailResponse }> {
      return adapter.call('archive_package', { depot_id: depotId });
    },
    templateReportForDepot(
      depotId: number,
      templateKey = 'acte',
    ): Promise<CeDepotTemplateReport> {
      return adapter.call('template_report_for_depot', {
        depot_id: depotId,
        template_key: templateKey,
      });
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
    settings(): Promise<CeSettingsResponse> {
      return adapter.call<CeSettingsResponse>('settings', {});
    },
    library(): Promise<CeLibraryResponse> {
      return adapter.call<CeLibraryResponse>('library', {});
    },
    saveOfficeIdentity(
      fields: Partial<CeOfficeIdentity>,
    ): Promise<{ identity: CeIdentityStatus; settings: CeSettingsResponse }> {
      return adapter.call('save_office_identity', { fields });
    },
    setFollowupSettings(
      params: CeFollowupSettings,
    ): Promise<{ followup_settings: CeFollowupSettings; settings: CeSettingsResponse }> {
      return adapter.call('set_followup_settings', {
        stale_days: params.stale_days,
        reminder_days: params.reminder_days,
        channel: params.channel,
      });
    },
    setSigningDateRule(rule: string): Promise<unknown> {
      return adapter.call('set_signing_date_rule', { rule });
    },
    setIdleLock(minutes: number): Promise<CeSecurityMutationResult> {
      return adapter.call<CeSecurityMutationResult>('set_idle_lock', { minutes });
    },
    unlockEncryption(passphrase: string): Promise<CeSecurityMutationResult> {
      return adapter.call<CeSecurityMutationResult>('unlock_encryption', { passphrase });
    },
    lockEncryption(): Promise<CeSecurityMutationResult> {
      return adapter.call<CeSecurityMutationResult>('lock_encryption', {});
    },
    rotatePassphrase(current: string, nextPassphrase: string): Promise<CeSecurityMutationResult> {
      return adapter.call<CeSecurityMutationResult>('rotate_passphrase', {
        current,
        new: nextPassphrase,
      });
    },
    healthCheck(): Promise<{ health: CeHealthStatus; pii_inventory: CePiiInventory }> {
      return adapter.call('health_check', {});
    },
    exportActivationRequest(
      destPath = '',
      officeName = '',
    ): Promise<CeExportActivationRequestResult> {
      return adapter.call<CeExportActivationRequestResult>('export_activation_request', {
        dest_path: destPath,
        ...(officeName ? { office_name: officeName } : {}),
      });
    },
    activateLicense(content: string): Promise<CeLicenseInfo> {
      return adapter.call<CeLicenseInfo>('activate_license', { content });
    },
    activateLicenseFile(sourcePath: string): Promise<CeLicenseInfo> {
      return adapter.call<CeLicenseInfo>('activate_license_file', { source_path: sourcePath });
    },
    deactivateLicense(destPath = ''): Promise<CeDeactivateLicenseResult> {
      return adapter.call<CeDeactivateLicenseResult>('deactivate_license', {
        dest_path: destPath,
      });
    },
    setTypeDocsPolicy(
      typeLabel: string,
      enforceBeforeIndex: boolean,
    ): Promise<CeDocsPolicyMutationResult> {
      return adapter.call<CeDocsPolicyMutationResult>('set_type_docs_policy', {
        type_label: typeLabel,
        enforce_before_index: enforceBeforeIndex,
      });
    },
    saveRequiredDocument(params: {
      type_label: string;
      label: string;
      mandatory: boolean;
      doc_id?: number;
    }): Promise<CeDocsPolicyMutationResult> {
      return adapter.call<CeDocsPolicyMutationResult>('save_required_document', {
        type_label: params.type_label,
        label: params.label,
        mandatory: params.mandatory,
        ...(params.doc_id !== undefined ? { doc_id: params.doc_id } : {}),
      });
    },
    deleteRequiredDocument(docId: number): Promise<CeDocsPolicyMutationResult> {
      return adapter.call<CeDocsPolicyMutationResult>('delete_required_document', {
        doc_id: docId,
      });
    },
    installLibrary(): Promise<CeLibraryResponse> {
      return adapter.call<CeLibraryResponse>('install_library', {});
    },
    templateReport(key: string): Promise<Record<string, unknown>> {
      return adapter.call<Record<string, unknown>>('template_report', { key });
    },
    downloadDefaultTemplate(key: string, destPath = ''): Promise<CeStagedFileResult> {
      return adapter.call<CeStagedFileResult>('download_default_template', {
        key,
        dest_path: destPath,
      });
    },
    downloadOfficeTemplate(key: string, destPath = ''): Promise<CeStagedFileResult> {
      return adapter.call<CeStagedFileResult>('download_office_template', {
        key,
        dest_path: destPath,
      });
    },
    importOfficeTemplate(key: string, sourcePath: string): Promise<CeTemplateImportResult> {
      return adapter.call<CeTemplateImportResult>('import_office_template', {
        key,
        source_path: sourcePath,
      });
    },
    restoreDefaultTemplate(key: string): Promise<CeTemplateImportResult> {
      return adapter.call<CeTemplateImportResult>('restore_default_template', { key });
    },
    backupCreate(destPath = ''): Promise<CeBackupCreateResult> {
      return adapter.call<CeBackupCreateResult>('backup_create', { dest_path: destPath });
    },
    backupVerify(sourcePath: string): Promise<CeBackupVerifyResult> {
      return adapter.call<CeBackupVerifyResult>('backup_verify', { source_path: sourcePath });
    },
    backupRestoreCheck(sourcePath: string, passphrase = ''): Promise<CeBackupRestoreCheckResult> {
      return adapter.call<CeBackupRestoreCheckResult>('backup_restore_check', {
        source_path: sourcePath,
        passphrase,
      });
    },
    auditExport(destPath = '', depotId?: number | null): Promise<CeStagedFileResult> {
      return adapter.call<CeStagedFileResult>('audit_export', {
        dest_path: destPath,
        ...(depotId != null ? { depot_id: depotId } : {}),
      });
    },
    securityStatus(): Promise<CeSecurityStatus> {
      return adapter.call<CeSecurityStatus>('security_status', {});
    },
    licenseStatus(): Promise<CeLicenseInfo> {
      return adapter.call<CeLicenseInfo>('license_status', {});
    },
    tafqeet(
      kind: string,
      value: string,
      grammaticalCase?: 'nom' | 'gen',
    ): Promise<TafqeetResult> {
      return adapter.call<TafqeetResult>('tafqeet', {
        kind,
        value,
        ...(grammaticalCase ? { grammatical_case: grammaticalCase } : {}),
      });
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
  library: () => ['ce', 'library'] as const,
};
