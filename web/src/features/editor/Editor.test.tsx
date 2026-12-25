import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../../api/bridge';
import { createCeApi } from '../../api/ceApi';
import type {
  CeDashboardResponse,
  CeDepotDetailResponse,
  CeMetaResponse,
  CePartyRecord,
} from '../../api/ceTypes';
import { App } from '../../app/App';

function makeMeta(): CeMetaResponse {
  return {
    contract: { api_version: '1.0' },
    states: [
      { key: 'DEPOSIT', label: 'إيداع' },
      { key: 'DRAFTED', label: 'محرَّر' },
      { key: 'APPROVED', label: 'معتمد' },
      { key: 'INDEXED', label: 'مفهرس' },
      { key: 'EXPORTED', label: 'مصدَّر' },
    ],
    act_types: ['بيع عقار', 'إيجار سكني'],
    signing_rules: [
      { key: 'last', label: 'آخر تاريخ إمضاء' },
      { key: 'first', label: 'أول تاريخ إمضاء' },
      { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
    ],
    variable_types: [
      { key: 'text', label: 'نص' },
      { key: 'amount', label: 'مبلغ (دج)' },
      { key: 'area', label: 'مساحة (م²)' },
      { key: 'date', label: 'تاريخ' },
    ],
    grammar_roles: [
      { key: 'seller', label: 'البائع' },
      { key: 'buyer', label: 'المشتري' },
    ],
    party_kinds: [
      { key: 'individual', label: 'شخص طبيعي' },
      { key: 'group', label: 'مجموعة / شركاء' },
      { key: 'entity', label: 'شخص معنوي' },
    ],
    modeles: [{ id: 1, label: 'نموذج بيع عقار', type_label: 'بيع عقار' }],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };
}

function makeDashboard(): CeDashboardResponse {
  return {
    identity: { complete: true, name_ar: 'مكتب الاختبار', wilaya: 'وهران' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 1, with_missing: 0, stale: 0 },
    modeles_count: 1,
    parity: { observed_rows: 26, official_files: 17, installed: 17, all_identical: true },
    audit: { ok: true },
    numbering: { ok: true },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [{ id: 10 }],
  };
}

function makeDraftedDetail(overrides?: Partial<CeDepotDetailResponse>): CeDepotDetailResponse {
  return {
    depot: {
      id: 10,
      ref_no: '10',
      year: 2026,
      party1: 'محمد أمين',
      party2: 'خالد سعيد',
      state: 'DRAFTED',
      type_acte_id: 1,
      is_approved: false,
      is_indexed: false,
      signing_date_rule: '',
    },
    type: { id: 1, label_ar: 'بيع عقار' },
    state_label: 'محرَّر',
    acte: null,
    draft: {
      id: 101,
      revision_no: 1,
      markdown: '# الموضوع\nبيع [العقار] بمبلغ [الثمن].',
      frozen: false,
    },
    clauses: [
      {
        position: 0,
        title: 'الموضوع',
        body: 'بيع [العقار] بمبلغ [الثمن].',
        segments: [
          { type: 'text', text: 'بيع ' },
          { type: 'variable', name: 'العقار', raw: 'العقار', value: 'شقة سكنية' },
          { type: 'text', text: ' بمبلغ ' },
          {
            type: 'variable',
            name: 'الثمن',
            raw: 'الثمن|amount_words',
            value: '1500000',
            tafqeet_kind: 'amount_words',
          },
          { type: 'text', text: '.' },
        ],
      },
      {
        position: 1,
        title: 'التسليم',
        body: 'يسلم في الموعد المحدد.',
        segments: [{ type: 'text', text: 'يسلم في الموعد المحدد.' }],
      },
    ],
    variables: [
      { name: 'العقار', vtype: 'text', value: 'شقة سكنية', occurrences: 1, clauses: [0] },
      { name: 'الثمن', vtype: 'amount', value: '1500000', occurrences: 1, clauses: [0] },
    ],
    warnings: [],
    excluded: [],
    manual_excluded: [],
    rule_hidden: [],
    clause_meta: { '0': { align: 'right' } },
    clause_rules: {},
    party_bindings: {},
    readiness: {
      ok: false,
      approvable: false,
      blocking: [{ field: 'الثمن', message: 'وثيقة ناقصة اختيارية' }],
      warnings: [],
      headline: 'مسوّدة قيد الإعداد',
    },
    validation: { errors: [], warnings: [], ok: true },
    transitions: [
      {
        source: 'DRAFTED',
        target: 'APPROVED',
        label: 'اعتماد المسوّدة الموقّعة',
        ok: true,
        reasons: [],
      },
    ],
    working_copy: {
      up_to_date: false,
      downloaded: true,
      exists_on_disk: true,
      filename: 'wc-10.docx',
      abs_path: '/tmp/wc-10.docx',
      reason: 'عدّل المستخدم نسخة Word خارجيًا',
      status: 'externally_modified',
    },
    signing: {
      date: '2026-12-20',
      rule: 'last',
      rule_label: 'آخر تاريخ إمضاء',
      office_default_rule: 'last',
      dates: [
        { seq: 1, signed_at: '2026-12-20', party_label: 'البائع', note: 'الجزائر', is_designated: 1 },
      ],
    },
    signing_dates: [
      { seq: 1, signed_at: '2026-12-20', party_label: 'البائع', note: 'الجزائر', is_designated: 1 },
    ],
    documents: [
      { label: 'عقد الملكية', stored_uuid: undefined },
    ],
    missing_documents: ['عقد الملكية'],
    docs_completeness: {
      status: 'none',
      label: 'لا توجد وثائق مرفقة',
      user_confirmed: false,
      attached_count: 0,
      total_expected: 1,
      docs_enforced: true,
      missing_documents: ['عقد الملكية'],
      blocking: true,
    },
    attestation: null,
    files: [],
    integrations: [],
    deliveries: [],
    archives: [],
    revisions: [{ revision_no: 1, current: true, frozen: false, reason: 'بداية المسوّدة' }],
    snapshots: [
      { revision: 2, current: true, reason: 'تعديل أخير', created_at: '2026-12-20T10:00:00', chars: 48 },
      { revision: 1, current: false, reason: 'نسخة أولية', created_at: '2026-12-20T09:00:00', chars: 32 },
    ],
    timeline: [{ label: 'إنشاء الملف', detail: 'استقبال الإيداع #10', at: '2026-12-20T08:00:00' }],
    export_templates: [{ key: 'acte', label: 'العقد الرسمي', group: 'رسمي', doc_type: 'acte' }],
    modeles: [{ id: 1, label: 'نموذج بيع عقار', type_label: 'بيع عقار', clause_count: 3, variable_count: 4 }],
    followups: [],
    ...overrides,
  };
}

function makeHarness(customCall?: (method: string, params: Record<string, unknown>, detail: CeDepotDetailResponse) => Promise<unknown>) {
  const detailState = makeDraftedDetail();
  const callSpy = vi.fn(async (method: string, params: Record<string, unknown> = {}) => {
    if (customCall) {
      const handled = await customCall(method, params, detailState);
      if (handled !== undefined) return handled;
    }
    if (method === 'meta') return makeMeta();
    if (method === 'dashboard') return makeDashboard();
    if (method === 'search_depots') {
      return {
        rows: [
          {
            id: 10,
            ref_no: '10',
            year: 2026,
            party1: 'محمد أمين',
            party2: 'خالد سعيد',
            state: 'DRAFTED',
            state_label: 'محرَّر',
          },
          {
            id: 11,
            ref_no: '11',
            year: 2026,
            party1: 'نورة بلقاسم',
            party2: '',
            state: 'DEPOSIT',
            state_label: 'إيداع',
          },
        ],
      };
    }
    if (method === 'depot_detail') return structuredClone(detailState);
    if (method === 'tafqeet') {
      return {
        text: 'مليون وخمسمائة ألف دينار جزائري',
        normalized: '1 500 000.00',
      };
    }
    if (method === 'preview_draft_text') {
      return { text: `معاينة من المحرك: ${String(params.markdown || '')}` };
    }
    if (method === 'security_status') return { locked: false };
    throw new Error(`Unexpected CE method: ${method}`);
  });

  const adapter: MatnBridgeAdapter = {
    transportKind: () => 'qwebchannel',
    isQt: () => true,
    transportLabel: () => 'وضع سطح المكتب (QWebChannel)',
    setOnUnauthorized: () => {},
    call: callSpy as unknown as MatnBridgeAdapter['call'],
    authStatus: vi.fn(async () => ({
      ok: true,
      required: false,
      authenticated: true,
      needsSetup: false,
      desktop: true,
    })),
    setupAuth: vi.fn(async () => ({ ok: true, token: 't' })),
    loginAuth: vi.fn(async () => ({ ok: true, token: 't' })),
    logoutAuth: vi.fn(async () => {}),
    pickOpenFile: vi.fn(async () => ({ source_path: '/tmp/import.docx', filename: 'import.docx' })),
    pickSaveFile: vi.fn(async () => '/tmp/out.zip'),
    triggerStagedDownload: vi.fn(async () => {}),
    saveGeneratedFile: vi.fn(async () => ({ cancelled: false, filename: 'acte-10.docx' })),
  };

  return { adapter, api: createCeApi(adapter), callSpy, detailState };
}

async function openEditorScreen(user: ReturnType<typeof userEvent.setup>, api: ReturnType<typeof createCeApi>) {
  render(<App api={api} />);
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
  });
  await user.click(screen.getByRole('button', { name: 'تحرير الملف' }));
}

describe('Matn React Editor Screen (Phase 4)', () => {
  it('renders empty state when DB has no depots and supports load_demo_data', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'search_depots') return { rows: [] };
      if (method === 'load_demo_data') return { depot_id: 10 };
      if (method === 'depot_detail') return detailState;
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لا توجد ملفات عقود بعد' })).toBeTruthy();
    });
    expect(screen.getByRole('button', { name: 'إيداع جديد' })).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'تحميل بيانات تجريبية' }));
    expect(callSpy).toHaveBeenCalledWith('load_demo_data', {});
  });

  it('auto-selects drafted depot, resolves tafqeet chips, focuses variable input on chip click, and filters locally without backend calls', async () => {
    const { api, callSpy } = makeHarness();
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(screen.getByText('فهرس البنود')).toBeTruthy();
    });

    // Python pre-segmented amount_words chip resolves via api.tafqeet
    await waitFor(() => {
      expect(screen.getAllByText('مليون وخمسمائة ألف دينار جزائري').length).toBeGreaterThan(0);
    });

    const depotDetailCallsBeforeSearch = callSpy.mock.calls.filter(
      ([m]) => m === 'depot_detail',
    ).length;

    // Local search benchmark parity check: filtering variables must make 0 depot_detail calls
    const searchInput = screen.getByLabelText('بحث في المتغيرات');
    await user.type(searchInput, 'الثمن');
    expect(document.querySelector('[data-var-input="العقار"]')).toBeNull();
    expect(document.querySelector('[data-var-input="الثمن"]')).toBeTruthy();
    const depotDetailCallsAfterSearch = callSpy.mock.calls.filter(
      ([m]) => m === 'depot_detail',
    ).length;
    expect(depotDetailCallsAfterSearch).toBe(depotDetailCallsBeforeSearch);

    // Clicking a variable chip clears search and focuses input
    const chip = document.querySelector('[data-chip-var="العقار"]') as HTMLElement;
    expect(chip).toBeTruthy();
    await user.click(chip);
    await waitFor(() => {
      const target = document.querySelector('[data-var-input="العقار"]') as HTMLInputElement;
      expect(target).toBeTruthy();
      expect(document.activeElement).toBe(target);
    });
  });

  it('guards unsaved markdown edits on navigation and saves draft cleanly via #btnSaveDraft', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method, params) => {
      if (method === 'save_draft') {
        detailState.draft!.markdown = String(params.markdown ?? '');
        return detailState;
      }
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: 'تحرير النص' })).toBeTruthy();
    });
    await user.click(screen.getByRole('tab', { name: 'تحرير النص' }));

    const mdArea = screen.getByLabelText('محرر النص المصدري للعقد') as HTMLTextAreaElement;
    await user.type(mdArea, ' إضافة');

    // Live preview updates from Python engine preview_draft_text
    await waitFor(() => {
      expect(document.getElementById('mdLivePreview')?.textContent).toContain('معاينة من المحرك');
    });

    expect(screen.getByText('حفظ التعديلات *')).toBeTruthy();

    // Switching screen while dirty triggers accessible confirmation dialog (never window.confirm)
    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    expect(screen.getByRole('alertdialog')).toBeTruthy();
    expect(screen.getByText('تعديلات غير محفوظة')).toBeTruthy();

    // Canceling keeps us in Editor with edits intact
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'إلغاء' }));
    expect(mdArea.value).toContain('إضافة');

    // Switching depot while dirty also triggers confirmation dialog
    await user.selectOptions(screen.getByLabelText('اختر ملف العقد'), '11');
    expect(screen.getByRole('alertdialog')).toBeTruthy();
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'إلغاء' }));

    // Save draft clears dirty state and allows clean navigation
    await user.click(screen.getByRole('button', { name: 'حفظ التعديلات *' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('save_draft', {
        depot_id: 10,
        markdown: expect.stringContaining('إضافة'),
        reason: 'حفظ من المحرر',
      });
    });
    await waitFor(() => {
      expect(screen.getByText('حفظ المسوّدة')).toBeTruthy();
    });
  });

  it('supports toolbar actions, clause add/options/rule, var rename, linguist, grammar, parties, and library', async () => {
    const partiesStore: CePartyRecord[] = [
      { id: 'p1', kind: 'individual', name: 'عمر بوزيد', summary: 'بائع', version: 1 },
    ];
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'clause_set_meta') return detailState;
      if (method === 'clause_add') return detailState;
      if (method === 'clause_duplicate') return detailState;
      if (method === 'clause_set_rule') return detailState;
      if (method === 'var_occurrences') {
        return { items: [{ clause_pos: 0, clause_title: 'الموضوع', snippet: 'بيع [العقار]' }] };
      }
      if (method === 'var_rename') return { count: 1, view: detailState };
      if (method === 'set_variable') return detailState;
      if (method === 'linguist_analyze') {
        return {
          count: 1,
          applicable_count: 1,
          sensitive_count: 0,
          suggestions: [
            { id: 's1', title: 'توحيد صياغة', reason: 'وضوح العبارة', clause_pos: 0, applicable: true, sensitive: false },
          ],
        };
      }
      if (method === 'linguist_apply') return { applied: 1, view: detailState };
      if (method === 'grammar_compute') return { word: 'البائع', phrase: 'حضر البائع' };
      if (method === 'append_grammar_phrase') return detailState;
      if (method === 'parties_list') return { rows: partiesStore };
      if (method === 'party_bind') return { binding: { var_name: 'العقار' }, view: detailState };
      if (method === 'search_clauses') {
        return { rows: [{ title: 'بند التسليم', body: 'نص بند جاهز' }] };
      }
      if (method === 'modele_save') {
        return { modele: { id: 9, label: 'نموذج جديد', type_label: 'بيع عقار' }, modeles: [] };
      }
      return undefined;
    });

    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(document.getElementById('btnAddClause')).toBeTruthy();
    });

    // Align cycle
    await user.click(document.getElementById('tbAlign') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('clause_set_meta', { depot_id: 10, pos: 0, align: 'justify' });
    });

    // Add clause modal
    await user.click(document.getElementById('btnAddClause') as HTMLElement);
    const clauseDialog = await screen.findByRole('dialog');
    await user.type(within(clauseDialog).getByPlaceholderText('مثال: الثمن وطريقة الدفع'), 'بند الضمان');
    await user.click(within(clauseDialog).getByRole('button', { name: 'إضافة البند' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('clause_add', expect.objectContaining({ depot_id: 10, title: 'بند الضمان' }));
    });

    // Var properties + rename
    await user.click(document.querySelector('[aria-label="خصائص المتغير العقار"]') as HTMLElement);
    const varDlg = await screen.findByRole('dialog');
    const nameInput = within(varDlg).getByLabelText(/اسم المتغير/) as HTMLInputElement;
    await user.clear(nameInput);
    await user.type(nameInput, 'العقار المبيع');
    await user.click(within(varDlg).getByRole('button', { name: 'حفظ' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('var_rename', {
        depot_id: 10,
        old_name: 'العقار',
        new_name: 'العقار المبيع',
      });
    });

    // Linguist analyze + apply
    await user.click(document.getElementById('toolLinguist') as HTMLElement);
    const lingDlg = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(lingDlg).getByText('توحيد صياغة')).toBeTruthy();
    });
    await user.click(within(lingDlg).getByLabelText('اختيار هذا الاقتراح للتطبيق'));
    await user.click(within(lingDlg).getByRole('button', { name: 'تطبيق المحدد' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('linguist_apply', {
        depot_id: 10,
        suggestion_ids: ['s1'],
        confirmed_sensitive: false,
      });
    });

    // Clause library
    await user.click(document.getElementById('toolClauseLib') as HTMLElement);
    const libDlg = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(libDlg).getByText('بند التسليم')).toBeTruthy();
    });
    await user.click(within(libDlg).getByRole('button', { name: 'إدراج' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('clause_add', {
        depot_id: 10,
        title: 'بند التسليم',
        body: 'نص بند جاهز',
      });
    });

    // Save model
    await user.click(document.getElementById('toolSaveModel') as HTMLElement);
    const saveMdlDlg = await screen.findByRole('dialog');
    await user.type(within(saveMdlDlg).getByLabelText(/اسم نموذج العقد/), 'نموذج بيع المكتب');
    await user.click(within(saveMdlDlg).getByRole('button', { name: 'حفظ النموذج' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('modele_save', {
        depot_id: 10,
        label: 'نموذج بيع المكتب',
        type_label: 'بيع عقار',
      });
    });

    // Parties bind
    await user.click(document.getElementById('toolParties') as HTMLElement);
    const partiesDlg = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(partiesDlg).getByText('عمر بوزيد')).toBeTruthy();
    });
    await user.click(within(partiesDlg).getByRole('button', { name: 'ربط بمتغير في العقد' }));
    await user.click(within(partiesDlg).getByRole('button', { name: 'ربط وحفظ اللقطة' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('party_bind', expect.objectContaining({ depot_id: 10, party_id: 'p1' }));
    });
  });

  it('handles externally modified working copy with explicit PreserveExternal dialog and backup_external=true, plus lifecycle actions & signing dates', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method, params) => {
      if (method === 'save_working_copy') {
        if (!params.backup_external) {
          throw new Error('الاحتفاظ بنسخة خارجية والتحديث مطلوب');
        }
        return {
          file: { action: 'updated', backup_path: '/tmp/wc-backup.docx' },
          view: detailState,
        };
      }
      if (method === 'set_docs_complete') {
        detailState.docs_completeness!.user_confirmed = Boolean(params.complete);
        return detailState;
      }
      if (method === 'set_signing_dates') {
        return { signing: detailState.signing, view: detailState };
      }
      if (method === 'approve') {
        detailState.depot.is_approved = true;
        detailState.depot.state = 'APPROVED';
        detailState.draft!.frozen = true;
        detailState.attestation = {
          number: 'ATT-10-1',
          docx_sha: 'abc123def456',
          exported: true,
        };
        return { view: detailState };
      }
      if (method === 'index_acte') {
        detailState.depot.is_indexed = true;
        detailState.depot.state = 'INDEXED';
        detailState.acte = { id: 1, repertoire: '22/2026', act_date: '2026-12-20' };
        return detailState;
      }
      if (method === 'export_document') {
        return { file: { id: 55 }, view: detailState };
      }
      if (method === 'template_report_for_depot') {
        return { missing_in_context: [], unused_tokens: ['حقل إضافي'], structure_problems: [] };
      }
      if (method === 'docx_import_preview') {
        return {
          filename: 'import.docx',
          clause_count: 2,
          markdown: '# مستورد\nنص مستورد',
          warnings: [],
          diff: { summary: { added: 1, modified: 0, removed: 0 }, items: [] },
        };
      }
      if (method === 'docx_import_apply') return detailState;
      return undefined;
    });

    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(document.getElementById('btnDownloadWorkingCopy')).toBeTruthy();
    });

    // Print notice (never window.print)
    await user.click(document.getElementById('btnPrintA4') as HTMLElement);
    expect(screen.getByText(/الطباعة والإخراج المعتمد يتمان عبر تصدير Word \/ PDF/)).toBeTruthy();

    // External modification guard -> PreserveExternalWorkingCopyDialog -> backup_external: true
    await user.click(document.getElementById('btnDownloadWorkingCopy') as HTMLElement);
    const warnDlg = await screen.findByRole('alertdialog');
    expect(within(warnDlg).getByText('تم اكتشاف تعديل خارجي')).toBeTruthy();
    await user.click(within(warnDlg).getByRole('button', { name: 'الاحتفاظ بنسخة خارجية والتحديث' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('save_working_copy', {
        depot_id: 10,
        template_key: 'acte',
        backup_external: true,
      });
    });

    // Signing dates modal add + save
    await user.click(document.getElementById('btnSigningDates') as HTMLElement);
    const sdDlg = await screen.findByRole('dialog');
    await user.click(within(sdDlg).getByRole('button', { name: 'إضافة تاريخ إمضاء' }));
    await user.click(within(sdDlg).getByRole('button', { name: 'حفظ تواريخ الإمضاء' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('set_signing_dates', expect.objectContaining({ depot_id: 10 }));
    });

    // Switch to Lifecycle mode: toggle docs completeness, approve, index, export
    await user.click(screen.getByRole('tab', { name: 'المراحل والوثائق' }));
    await waitFor(() => {
      expect(document.getElementById('btnToggleDocsComplete')).toBeTruthy();
    });
    await user.click(document.getElementById('btnToggleDocsComplete') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('set_docs_complete', { depot_id: 10, complete: true });
    });

    // Approve + Index + Export
    await user.click(document.querySelector('[data-advance-target="APPROVED"]') as HTMLElement);
    const appDlg = await screen.findByRole('dialog');
    await user.click(within(appDlg).getByRole('button', { name: 'اعتماد وتجميد الآن' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('approve', expect.objectContaining({ depot_id: 10 }));
    });

    await waitFor(() => {
      expect(document.getElementById('lcIndexBtn')).toBeTruthy();
    });
    await user.click(document.getElementById('lcIndexBtn') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('index_acte', { depot_id: 10 });
    });

    await waitFor(() => {
      expect(document.getElementById('lcExportBtn')).toBeTruthy();
    });
    await user.click(document.getElementById('lcExportBtn') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('export_document', { depot_id: 10, template_key: 'acte' });
    });

    // Preview report for depot modal
    await user.click(document.getElementById('toolPreviewReport') as HTMLElement);
    const repDlg = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(repDlg).getByText('بنية حلقات وشروط القالب سليمة 100%.')).toBeTruthy();
    });
    await user.click(within(repDlg).getByRole('button', { name: 'إغلاق' }));
  });

  it('previews a selected Word file, displays warnings, and applies the reviewed import through Python', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'docx_import_preview') {
        return {
          filename: 'import.docx',
          clause_count: 3,
          markdown: '# نص مستورد أولي',
          warnings: ['تم تجاهل صورة غير مدعومة'],
          diff: { summary: { added: 1, modified: 1, removed: 0 }, items: [] },
        };
      }
      if (method === 'docx_import_apply') return detailState;
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => expect(document.getElementById('toolImportDocx')).toBeTruthy());
    await user.click(document.getElementById('toolImportDocx') as HTMLElement);

    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('استيراد Word: import.docx')).toBeTruthy();
    expect(within(dialog).getByText(/تم تجاهل صورة غير مدعومة/)).toBeTruthy();

    const reviewedText = within(dialog).getByLabelText(/النص المحوّل/) as HTMLTextAreaElement;
    await user.clear(reviewedText);
    await user.type(reviewedText, 'نص مستورد بعد المراجعة');
    await user.click(
      within(dialog).getByRole('button', { name: 'اعتماد الاستيراد وحفظ لقطة' }),
    );

    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('docx_import_preview', {
        filename: 'import.docx',
        source_path: '/tmp/import.docx',
        depot_id: 10,
      });
      expect(callSpy).toHaveBeenCalledWith('docx_import_apply', {
        depot_id: 10,
        markdown: 'نص مستورد بعد المراجعة',
        filename: 'import.docx',
      });
    });
    expect(api.adapter.pickOpenFile).toHaveBeenCalled();
  });

  it('loads snapshot differences and restores an earlier snapshot as a new revision', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'snapshot_diff') {
        return {
          from_rev: 1,
          to_rev: 2,
          summary: { added: 1, modified: 1, removed: 0 },
          items: [
            {
              title: 'بند التسليم',
              status: 'modified',
              before: 'صياغة سابقة',
              after: 'صياغة محدثة',
            },
          ],
        };
      }
      if (method === 'restore_snapshot') return detailState;
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await user.click(document.getElementById('toolSnapshots') as HTMLElement);
    const snapshots = await screen.findByRole('dialog');
    expect(within(snapshots).getByText('سجل لقطات المسوّدة والمقارنة')).toBeTruthy();
    await user.click(document.querySelector('[data-diff-snap="1"]') as HTMLElement);

    const diff = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(diff).getByText('صياغة سابقة')).toBeTruthy();
      expect(within(diff).getByText('صياغة محدثة')).toBeTruthy();
    });
    await user.click(within(diff).getByRole('button', { name: 'إغلاق النافذة' }));

    await user.click(document.getElementById('toolSnapshots') as HTMLElement);
    await screen.findByRole('dialog');
    await user.click(document.querySelector('[data-restore-snap="1"]') as HTMLElement);

    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('snapshot_diff', {
        depot_id: 10,
        from_rev: 1,
      });
      expect(callSpy).toHaveBeenCalledWith('restore_snapshot', {
        depot_id: 10,
        revision: 1,
      });
    });
  });

  it('shows variable occurrences and removes the chosen variable through the engine without losing editor context', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'var_occurrences') {
        return {
          items: [
            { clause_pos: 1, clause_title: 'التسليم', snippet: 'يسلم [العقار] في الموعد المحدد' },
          ],
        };
      }
      if (method === 'var_remove') return { count: 1, view: detailState };
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await user.click(document.querySelector('[aria-label="خصائص المتغير العقار"]') as HTMLElement);
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('البند 2: التسليم')).toBeTruthy();
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('var_occurrences', {
        depot_id: 10,
        name: 'العقار',
      });
    });

    await user.click(within(dialog).getByRole('button', { name: /البند 2: التسليم/ }));
    expect(screen.queryByRole('dialog')).toBeNull();

    await user.click(document.querySelector('[aria-label="خصائص المتغير العقار"]') as HTMLElement);
    const properties = await screen.findByRole('dialog');
    await user.click(within(properties).getByRole('button', { name: 'حذف من النص' }));
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('var_remove', {
        depot_id: 10,
        name: 'العقار',
        replace_with: '',
      });
    });
    expect(screen.getByText('تمت إزالة المتغير من النص')).toBeTruthy();
  });

  it('preserves user edits and shows error alert cleanly when saveDraft fails', async () => {
    const { api } = makeHarness(async (method) => {
      if (method === 'save_draft') {
        throw new Error('تعذّر الحفظ بسبب قفل قاعدة البيانات');
      }
      return undefined;
    });
    const user = userEvent.setup();
    await openEditorScreen(user, api);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: 'تحرير النص' })).toBeTruthy();
    });
    await user.click(screen.getByRole('tab', { name: 'تحرير النص' }));

    const mdArea = screen.getByLabelText('محرر النص المصدري للعقد') as HTMLTextAreaElement;
    await user.type(mdArea, ' سطر غير محفوظ');

    await user.click(screen.getByRole('button', { name: 'حفظ التعديلات *' }));
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('تعذّر الحفظ بسبب قفل قاعدة البيانات');
    });
    expect(mdArea.value).toContain('سطر غير محفوظ');
    expect(screen.getByText('حفظ التعديلات *')).toBeTruthy();
  });

  it('records registration and land registry references with the correct engine payloads', async () => {
    const { api, callSpy, detailState } = makeHarness(async (method) => {
      if (method === 'record_registration' || method === 'record_publication') return detailState;
      return undefined;
    });
    detailState.depot.is_approved = true;
    detailState.depot.is_indexed = true;
    detailState.depot.state = 'INDEXED';
    detailState.acte = { id: 1, repertoire: '22/2026', act_date: '2026-12-20' };

    const user = userEvent.setup();
    await openEditorScreen(user, api);
    await user.click(screen.getByRole('tab', { name: 'المراحل والوثائق' }));

    await user.click(document.getElementById('lcRegBtn') as HTMLElement);
    const registrationDialog = await screen.findByRole('dialog');
    await user.type(within(registrationDialog).getByLabelText('رقم المرجع *'), 'REG-2026-10');
    await user.type(within(registrationDialog).getByLabelText('مكتب التسجيل *'), 'مفتشية التسجيل بوهران');
    await user.clear(within(registrationDialog).getByLabelText('الرسوم (دج)'));
    await user.type(within(registrationDialog).getByLabelText('الرسوم (دج)'), '12500');
    await user.type(within(registrationDialog).getByLabelText('ملاحظة'), 'وصل التسجيل');
    await user.click(within(registrationDialog).getByRole('button', { name: 'حفظ المرجع' }));

    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('record_registration', {
        depot_id: 10,
        ref_no: 'REG-2026-10',
        ref_date: expect.any(String),
        office_name: 'مفتشية التسجيل بوهران',
        tax: 12500,
        note: 'وصل التسجيل',
      });
    });

    await user.click(document.getElementById('lcPubBtn') as HTMLElement);
    const publicationDialog = await screen.findByRole('dialog');
    await user.type(within(publicationDialog).getByLabelText('رقم المرجع *'), 'PUB-2026-10');
    await user.type(within(publicationDialog).getByLabelText('المحافظة العقارية *'), 'المحافظة العقارية وهران');
    await user.clear(within(publicationDialog).getByLabelText('الرسوم (دج)'));
    await user.type(within(publicationDialog).getByLabelText('الرسوم (دج)'), '8500');
    await user.click(within(publicationDialog).getByRole('button', { name: 'حفظ المرجع' }));

    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('record_publication', {
        depot_id: 10,
        ref_no: 'PUB-2026-10',
        ref_date: expect.any(String),
        conservancy: 'المحافظة العقارية وهران',
        tax: 8500,
        note: '',
      });
    });
  });

  it('records delivery, issues and lists receipt prints, and creates an archive package', async () => {
    const { api, callSpy, detailState, adapter } = makeHarness(async (method) => {
      if (method === 'deliver') return detailState;
      if (method === 'delivery_receipt') {
        return {
          file_id: 88,
          filename: 'وصل-التسليم-33.docx',
          receipt: { reprint: false, print_no: 1 },
          view: detailState,
        };
      }
      if (method === 'receipt_history') {
        return {
          rows: [
            {
              print_no: 2,
              reprint: true,
              at: '2026-12-24T10:30:00',
              bytes: 2048,
              sha256: 'abcdef1234567890',
            },
          ],
        };
      }
      if (method === 'archive_package') return { archive: { id: 7 }, view: detailState };
      return undefined;
    });
    detailState.depot.is_approved = true;
    detailState.depot.is_indexed = true;
    detailState.depot.state = 'INDEXED';
    detailState.acte = { id: 1, repertoire: '22/2026', act_date: '2026-12-20' };
    detailState.deliveries = [
      { id: 33, doc_kind: 'نسخة العقد', recipient: 'علي بن عمر', delivered_at: '2026-12-21' },
    ];

    const user = userEvent.setup();
    await openEditorScreen(user, api);
    await user.click(screen.getByRole('tab', { name: 'المراحل والوثائق' }));

    await user.click(document.getElementById('lcDelivBtn') as HTMLElement);
    const deliveryDialog = await screen.findByRole('dialog');
    await user.type(within(deliveryDialog).getByLabelText('اسم المستلم *'), 'محمد أمين');
    await user.type(within(deliveryDialog).getByLabelText('رقم الوصل/المرجع'), 'DEL-2026-10');
    await user.type(within(deliveryDialog).getByLabelText('ملاحظة'), 'تسليم نسخة أصلية');
    await user.click(within(deliveryDialog).getByRole('button', { name: 'تسجيل التسليم' }));

    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('deliver', {
        depot_id: 10,
        doc_kind: 'نسخة العقد',
        recipient: 'محمد أمين',
        ref_no: 'DEL-2026-10',
        note: 'تسليم نسخة أصلية',
      });
    });

    await user.click(document.querySelector('[data-receipt-docx="33"]') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('delivery_receipt', {
        depot_id: 10,
        delivery_id: 33,
        as_pdf: false,
      });
      expect(adapter.saveGeneratedFile).toHaveBeenCalledWith(88);
    });

    await user.click(document.querySelector('[data-receipt-hist="33"]') as HTMLElement);
    const historyDialog = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(historyDialog).getByText('طبعة #2 (معادة)')).toBeTruthy();
      expect(callSpy).toHaveBeenCalledWith('receipt_history', {
        depot_id: 10,
        delivery_id: 33,
      });
    });
    await user.click(within(historyDialog).getByRole('button', { name: 'إغلاق' }));

    await user.click(document.getElementById('lcArchBtn') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('archive_package', { depot_id: 10 });
    });
  });


  it('exports an official PDF and generates a PDF delivery receipt through the Python engine', async () => {
    const { api, callSpy, detailState, adapter } = makeHarness(async (method) => {
      if (method === 'export_pdf') {
        return {
          file: { id: 77, faithful: true, note: 'مطابق للأصل' },
          view: detailState,
        };
      }
      if (method === 'delivery_receipt') {
        return {
          file_id: 89,
          filename: 'وصل-التسليم-33.pdf',
          receipt: { reprint: false, print_no: 1 },
          view: detailState,
        };
      }
      return undefined;
    });
    detailState.depot.is_approved = true;
    detailState.depot.is_indexed = true;
    detailState.depot.state = 'INDEXED';
    detailState.acte = { id: 1, repertoire: '22/2026', act_date: '2026-12-20' };
    detailState.files = [
      {
        id: 55,
        doc_type: 'acte',
        mode: 'official',
        original_name: 'العقد-22-2026.docx',
        sha256: 'fedcba9876543210',
        bytes: 4096,
      },
    ];
    detailState.deliveries = [
      { id: 33, doc_kind: 'نسخة العقد', recipient: 'محمد أمين', delivered_at: '2026-12-24' },
    ];

    const user = userEvent.setup();
    await openEditorScreen(user, api);
    await user.click(screen.getByRole('tab', { name: 'المراحل والوثائق' }));

    await user.click(document.querySelector('[data-export-pdf="55"]') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('export_pdf', {
        depot_id: 10,
        generated_id: 55,
      });
    });

    await user.click(document.querySelector('[data-receipt-pdf="33"]') as HTMLElement);
    await waitFor(() => {
      expect(callSpy).toHaveBeenCalledWith('delivery_receipt', {
        depot_id: 10,
        delivery_id: 33,
        as_pdf: true,
      });
      expect(adapter.saveGeneratedFile).toHaveBeenCalledWith(89);
    });
  });

});
