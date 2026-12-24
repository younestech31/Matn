import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../../api/bridge';
import { createCeApi } from '../../api/ceApi';
import type {
  CeDashboardResponse,
  CeLibraryResponse,
  CeLicenseInfo,
  CeMetaResponse,
  CeSettingsResponse,
} from '../../api/ceTypes';
import { App } from '../../app/App';

function makeMeta(licenseOverrides: Partial<CeLicenseInfo> = {}): CeMetaResponse {
  return {
    contract: { api_version: '1.0' },
    states: [{ key: 'DEPOSIT', label: 'إيداع' }],
    act_types: ['بيع عقار', 'إيجار سكني'],
    signing_rules: [
      { key: 'last', label: 'آخر تاريخ إمضاء' },
      { key: 'first', label: 'أول تاريخ إمضاء' },
      { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
    ],
    modeles: [{ id: 1 }],
    license: {
      enforcement_paused: false,
      enforced: true,
      licensed: false,
      status: 'unlicensed',
      device_code: 'AB12-CD34',
      device_id: '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef',
      ...licenseOverrides,
    },
  };
}

function makeDashboard(): CeDashboardResponse {
  return {
    identity: { complete: false, name_ar: '', wilaya: '' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 0, with_missing: 0, stale: 0 },
    modeles_count: 1,
    parity: { observed_rows: 17, official_files: 17, installed: 17, all_identical: true },
    audit: { ok: true },
    numbering: { ok: true, chained: 4 },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [{ id: 1 }],
  };
}

function makeInitialSettings(overrides: Partial<CeSettingsResponse> = {}): CeSettingsResponse {
  return {
    office: {
      name_ar: '',
      name_fr: '',
      addr_ar: '',
      addr_fr: '',
      wilaya: '',
      baladia: '',
      tasjil_office: '',
      tel: '',
      fax: '',
      mail: '',
    },
    identity: { complete: false, missing: ['name_ar', 'addr_ar', 'wilaya'] },
    followup_settings: { stale_days: 7, reminder_days: 3, channel: 'هاتف' },
    signing_date_rule: 'last',
    system: { db_bytes: 65536 },
    encryption: { configured: true, unlocked: true },
    auto_managed: false,
    idle_lock_minutes: 15,
    health: {
      checks: [
        { label: 'سلامة قاعدة البيانات', status: 'ok', detail: 'PRAGMA quick_check ok' },
        { label: 'سلسلة التدقيق', status: 'ok' },
      ],
    },
    pii_inventory: { plaintext_values: 0 },
    audit: { ok: true, message: 'OK' },
    audit_entries: [
      {
        id: 12,
        at: '2026-04-01T10:20:00Z',
        actor: 'الموثق',
        action: 'settings.save',
        detail: 'تحديث بيانات المكتب',
        req_ref: 'REQ-CFG-01',
      },
    ],
    numbering: { ok: true, chained: 4 },
    license: {
      licensed: false,
      enforced: true,
      enforcement_paused: false,
      status: 'unlicensed',
      device_code: 'AB12-CD34',
      device_id: '0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef',
    },
    docs_policies: [
      {
        type_label: 'بيع عقار',
        enforce_before_index: false,
        required_docs: [
          { id: 101, label: 'بطاقة التعريف الوطنية', mandatory: true },
        ],
      },
      {
        type_label: 'إيجار سكني',
        enforce_before_index: true,
        required_docs: [],
      },
    ],
    ...overrides,
  };
}

function makeInitialLibrary(): CeLibraryResponse {
  return {
    parity: {
      observed_rows: 2,
      official_files: 1,
      installed: 1,
      all_identical: true,
      reconciliation: 'تمت مطابقة القوالب الرسمية بنجاح',
    },
    rows: [
      {
        key: 'acte',
        label: 'العقد الرسمي',
        group: 'العقود',
        status: 'INSTALLED',
        default_available: true,
        office_state: 'active',
        office_imported_at: '2026-04-02T09:00:00Z',
        note: 'قالب التحرير الأساسي',
      },
      {
        key: 'note_only',
        label: 'محضر بدون قالب Word',
        group: 'متفرقات',
        status: 'NONE',
      },
    ],
  };
}

function makeAdapter(options?: {
  initialSettings?: Partial<CeSettingsResponse>;
  initialLibrary?: CeLibraryResponse;
  pickOpenFileImpl?: MatnBridgeAdapter['pickOpenFile'];
  pickSaveFileImpl?: MatnBridgeAdapter['pickSaveFile'];
  triggerStagedDownloadImpl?: MatnBridgeAdapter['triggerStagedDownload'];
  overrideCall?: (
    method: string,
    params: Record<string, unknown>,
    defaultImpl: () => Promise<unknown>,
  ) => Promise<unknown>;
}): {
  adapter: MatnBridgeAdapter;
  calls: Array<{ method: string; params: Record<string, unknown> }>;
} {
  let settingsState = makeInitialSettings(options?.initialSettings);
  let libraryState = options?.initialLibrary ? { ...options.initialLibrary } : makeInitialLibrary();
  let nextDocId = 200;
  const calls: Array<{ method: string; params: Record<string, unknown> }> = [];

  const callImpl = async (method: string, params: Record<string, unknown> = {}) => {
    calls.push({ method, params });

    const runDefault = async (): Promise<unknown> => {
      if (method === 'meta') {
        return makeMeta(settingsState.license);
      }
      if (method === 'dashboard') {
        return makeDashboard();
      }
      if (method === 'settings') {
        return structuredClone(settingsState);
      }
      if (method === 'library') {
        return structuredClone(libraryState);
      }
      if (method === 'save_office_identity') {
        const fields = (params.fields ?? {}) as Record<string, string>;
        settingsState = {
          ...settingsState,
          office: { ...settingsState.office, ...fields },
          identity: {
            complete: Boolean(fields.name_ar && fields.addr_ar && fields.wilaya),
          },
        };
        return { identity: settingsState.identity, settings: structuredClone(settingsState) };
      }
      if (method === 'set_followup_settings') {
        settingsState = {
          ...settingsState,
          followup_settings: {
            stale_days: Number(params.stale_days ?? 7),
            reminder_days: Number(params.reminder_days ?? 3),
            channel: String(params.channel ?? 'هاتف'),
          },
        };
        return { followup_settings: settingsState.followup_settings, settings: structuredClone(settingsState) };
      }
      if (method === 'set_signing_date_rule') {
        settingsState = { ...settingsState, signing_date_rule: String(params.rule ?? 'last') };
        return { rule: settingsState.signing_date_rule };
      }
      if (method === 'set_idle_lock') {
        settingsState = { ...settingsState, idle_lock_minutes: Number(params.minutes ?? 0) };
        return { idle_lock_minutes: settingsState.idle_lock_minutes, security: {} };
      }
      if (method === 'lock_encryption') {
        settingsState = {
          ...settingsState,
          encryption: { ...settingsState.encryption, unlocked: false },
        };
        return { security: { locked: true } };
      }
      if (method === 'unlock_encryption') {
        if (params.passphrase !== 'correct-pass') {
          throw new Error('عبارة المرور غير صحيحة');
        }
        settingsState = {
          ...settingsState,
          encryption: { ...settingsState.encryption, unlocked: true },
        };
        return { unlocked: true, security: { locked: false } };
      }
      if (method === 'rotate_passphrase') {
        return { result: true, security: { locked: false } };
      }
      if (method === 'health_check') {
        return { health: settingsState.health, pii_inventory: settingsState.pii_inventory };
      }
      if (method === 'set_type_docs_policy') {
        const t = String(params.type_label);
        const enforce = Boolean(params.enforce_before_index);
        settingsState = {
          ...settingsState,
          docs_policies: settingsState.docs_policies.map((dp) =>
            dp.type_label === t ? { ...dp, enforce_before_index: enforce } : dp,
          ),
        };
        return { rows: settingsState.docs_policies };
      }
      if (method === 'save_required_document') {
        const t = String(params.type_label);
        const label = String(params.label);
        const mandatory = Boolean(params.mandatory);
        nextDocId += 1;
        settingsState = {
          ...settingsState,
          docs_policies: settingsState.docs_policies.map((dp) =>
            dp.type_label === t
              ? {
                  ...dp,
                  required_docs: [...dp.required_docs, { id: nextDocId, label, mandatory }],
                }
              : dp,
          ),
        };
        return { rows: settingsState.docs_policies };
      }
      if (method === 'delete_required_document') {
        const id = Number(params.doc_id);
        settingsState = {
          ...settingsState,
          docs_policies: settingsState.docs_policies.map((dp) => ({
            ...dp,
            required_docs: dp.required_docs.filter((doc) => doc.id !== id),
          })),
        };
        return { rows: settingsState.docs_policies };
      }
      if (method === 'export_activation_request') {
        return {
          request: { device_code: 'AB12-CD34' },
          request_file: { staged_rel: params.dest_path ? undefined : 'downloads/req.json' },
        };
      }
      if (method === 'activate_license' || method === 'activate_license_file') {
        settingsState = {
          ...settingsState,
          license: {
            ...settingsState.license,
            licensed: true,
            status: 'active',
            edition: 'commercial',
            license_id: 'LIC-2026-01',
            office_name: 'مكتب الجزائر',
          },
        };
        return settingsState.license;
      }
      if (method === 'deactivate_license') {
        settingsState = {
          ...settingsState,
          license: {
            ...settingsState.license,
            licensed: false,
            status: 'transferred',
          },
        };
        return {
          receipt_file: { staged_rel: params.dest_path ? undefined : 'downloads/receipt.json' },
        };
      }
      if (method === 'install_library') {
        return structuredClone(libraryState);
      }
      if (method === 'template_report') {
        return { key: params.key, ok: true, placeholders: ['party1', 'party2'] };
      }
      if (method === 'download_default_template' || method === 'download_office_template') {
        return { staged_rel: params.dest_path ? undefined : 'downloads/tpl.docx' };
      }
      if (method === 'import_office_template') {
        libraryState = {
          ...libraryState,
          rows: libraryState.rows.map((row) =>
            row.key === params.key
              ? { ...row, office_state: 'active', office_imported_at: '2026-04-05T10:00:00Z' }
              : row,
          ),
        };
        return { warnings: ['تأكد من الحقل [التاريخ]'], label: 'العقد الرسمي' };
      }
      if (method === 'restore_default_template') {
        libraryState = {
          ...libraryState,
          rows: libraryState.rows.map((row) =>
            row.key === params.key
              ? { ...row, office_state: 'default', office_imported_at: null }
              : row,
          ),
        };
        return { label: 'العقد الرسمي' };
      }
      if (method === 'backup_create') {
        return {
          bytes: 4096,
          staged_rel: params.dest_path ? undefined : 'downloads/backup.ceb',
          info: { encrypted: true },
        };
      }
      if (method === 'backup_verify') {
        return { ok: true, bytes: 2048, sha256: 'abcdef1234567890fedcba', entries: 5 };
      }
      if (method === 'backup_restore_check') {
        return { ok: true, report: { files: 7 } };
      }
      if (method === 'audit_export') {
        return { staged_rel: params.dest_path ? undefined : 'downloads/audit.json' };
      }
      if (method === 'modeles_list') {
        return { rows: [] };
      }
      return {};
    };

    if (options?.overrideCall) {
      return options.overrideCall(method, params, runDefault);
    }
    return runDefault();
  };

  const adapter: MatnBridgeAdapter = {
    isQt: () => false,
    transportKind: () => 'http',
    transportLabel: () => 'وضع المعاينة المحلي (HTTP)',
    setOnUnauthorized: () => undefined,
    authStatus: async () => ({
      ok: true,
      required: false,
      authenticated: true,
      needsSetup: false,
    }),
    setupAuth: async () => ({ ok: true, token: 't' }),
    loginAuth: async () => ({ ok: true, token: 't' }),
    logoutAuth: async () => undefined,
    call: async <T,>(method: string, params: Record<string, unknown> = {}) =>
      (await callImpl(method, params)) as T,
    pickOpenFile:
      options?.pickOpenFileImpl ??
      vi.fn(async () => ({ source_path: 'uploads/picked.lic', filename: 'picked.lic' })),
    pickSaveFile: options?.pickSaveFileImpl ?? vi.fn(async () => ''),
    triggerStagedDownload: options?.triggerStagedDownloadImpl ?? vi.fn(async () => undefined),
    saveGeneratedFile: async () => ({}),
  };

  return { adapter, calls };
}

async function openSettingsScreen(adapter: MatnBridgeAdapter) {
  const user = userEvent.setup();
  const api = createCeApi(adapter);
  render(<App api={api} />);

  const navBtn = await screen.findByRole('button', { name: 'الإعدادات' });
  await user.click(navBtn);
  await screen.findByRole('heading', { name: 'الإعدادات والتدقيق' });
  return user;
}

describe('Settings Phase 3 screen', () => {
  it('renders all 9 settings sections, PII/DB info, and saves office identity + followup + signing rule', async () => {
    const { adapter, calls } = makeAdapter();
    const user = await openSettingsScreen(adapter);

    expect(screen.getByRole('heading', { name: 'هوية المكتب' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'ترخيص الجهاز (بدون اتصال)' })).toBeTruthy();
    expect(
      screen.getByRole('heading', { name: 'سياسة الوثائق الإلزامية حسب نوع العقد' }),
    ).toBeTruthy();
    expect(
      screen.getByRole('heading', { name: 'سياسة متابعة النواقص وتواريخ الإمضاء' }),
    ).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'قفل الخمول والوصول المشفّر' })).toBeTruthy();
    expect(
      screen.getByRole('heading', { name: 'فحص صحة النظام وجرد البيانات الشخصية' }),
    ).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'النسخ الاحتياطي وفحص الاستعادة' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'مكتبة القوالب وتخصيصها' })).toBeTruthy();
    expect(screen.getByRole('heading', { name: 'سجل التدقيق الأخير' })).toBeTruthy();

    expect(screen.getByText('64.0 KB')).toBeTruthy();
    expect(screen.getByText('REQ-CFG-01')).toBeTruthy();
    expect(screen.getByText('ناقصة')).toBeTruthy();

    await user.type(screen.getByLabelText('الاسم بالعربية *'), 'مكتب الأستاذ كريم');
    await user.type(screen.getByLabelText('العنوان بالعربية *'), 'شارع الحرية');
    await user.type(screen.getByLabelText('الولاية *'), 'الجزائر');
    await user.click(screen.getByRole('button', { name: 'حفظ هوية المكتب' }));

    await screen.findByText('تم حفظ هوية المكتب');
    await waitFor(() => expect(screen.getByText('مكتملة')).toBeTruthy());

    await user.selectOptions(
      screen.getByLabelText('قاعدة تاريخ الإمضاء الافتراضية للعقود متعددة التوقيع'),
      'first',
    );
    await user.click(screen.getByRole('button', { name: 'حفظ قاعدة الإمضاء' }));
    await screen.findByText('تم حفظ قاعدة تاريخ الإمضاء الافتراضية');

    await user.click(screen.getByRole('button', { name: 'حفظ سياسة المتابعة' }));
    await screen.findByText('تم حفظ سياسة المتابعة');

    expect(calls.some((c) => c.method === 'save_office_identity')).toBe(true);
    expect(calls.some((c) => c.method === 'set_signing_date_rule' && c.params.rule === 'first')).toBe(
      true,
    );
    expect(calls.some((c) => c.method === 'set_followup_settings')).toBe(true);
  });

  it('persists selectedPolicyType across navigation and manages docs policies via Python bridge', async () => {
    const { adapter, calls } = makeAdapter();
    const user = await openSettingsScreen(adapter);

    const policySelect = screen.getByLabelText('نوع العقد') as HTMLSelectElement;
    expect(policySelect.value).toBe('بيع عقار');

    await user.selectOptions(policySelect, 'إيجار سكني');
    expect((screen.getByLabelText('نوع العقد') as HTMLSelectElement).value).toBe('إيجار سكني');

    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    await screen.findByRole('button', { name: 'الإعدادات' });
    await user.click(screen.getByRole('button', { name: 'الإعدادات' }));

    await waitFor(() => {
      expect((screen.getByLabelText('نوع العقد') as HTMLSelectElement).value).toBe('إيجار سكني');
    });

    await user.type(screen.getByLabelText('إضافة وثيقة لهذا النوع *'), 'عقد الملكية');
    await user.click(screen.getByRole('button', { name: 'إضافة الوثيقة' }));
    await screen.findByText('أُضيفت الوثيقة «عقد الملكية»');
    expect(screen.getByText('عقد الملكية')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'حذف الوثيقة عقد الملكية' }));
    await screen.findByText('حُذفت الوثيقة من قائمة النوع');
    expect(screen.queryByText('عقد الملكية')).toBeNull();

    await user.click(screen.getByLabelText('إلزام إرفاق الوثائق الإلزامية قبل الفهرسة لهذا النوع'));
    expect(
      calls.some(
        (c) =>
          c.method === 'set_type_docs_policy' &&
          c.params.type_label === 'إيجار سكني' &&
          c.params.enforce_before_index === false,
      ),
    ).toBe(true);
  });

  it('handles licensing export, text/file activation, and safe deactivation save-dialog cancellation', async () => {
    let pickSaveCall = 0;
    const pickSaveFileImpl = vi.fn(async () => {
      pickSaveCall += 1;
      // First save call = export activation request -> stage download;
      // Second save call = deactivate receipt cancel -> return null!
      return pickSaveCall === 1 ? '' : null;
    });
    const triggerStagedDownloadImpl = vi.fn(async () => undefined);
    const { adapter, calls } = makeAdapter({
      pickSaveFileImpl,
      triggerStagedDownloadImpl,
    });
    const user = await openSettingsScreen(adapter);

    await user.click(screen.getByRole('button', { name: 'نسخ الرمز' }));
    await screen.findByText(/تم نسخ رمز الجهاز|رمز الجهاز:/);

    await user.click(screen.getByRole('button', { name: 'تصدير طلب التفعيل (.json)' }));
    await screen.findByText('تم تصدير ملف طلب التفعيل');
    expect(triggerStagedDownloadImpl).toHaveBeenCalledWith('downloads/req.json');

    // Empty activation submit shows error notice without calling activate_license
    await user.click(screen.getByRole('button', { name: 'تفعيل الترخيص على هذا الجهاز' }));
    await screen.findByText('اختر ملف ترخيص أو الصق محتواه أولًا');
    expect(calls.some((c) => c.method === 'activate_license')).toBe(false);

    // Activate via picked license file
    await user.click(screen.getByRole('button', { name: 'اختيار ملف ترخيص (.lic / .json)' }));
    await screen.findByText('تم تفعيل ترخيص الجهاز بنجاح');
    expect(screen.getByText('LIC-2026-01 — مكتب الجزائر')).toBeTruthy();

    // Open deactivation confirm dialog -> confirm -> pickSaveFile returns null -> MUST NOT call deactivate_license
    await user.click(screen.getByRole('button', { name: 'إلغاء التفعيل للنقل إلى جهاز آخر' }));
    const confirmDlg = await screen.findByRole('alertdialog');
    expect(confirmDlg).toBeTruthy();

    await user.click(within(confirmDlg).getByRole('button', { name: 'إلغاء التفعيل وإصدار الوصل' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(calls.some((c) => c.method === 'deactivate_license')).toBe(false);
  });

  it('supports vault lock/unlock/rotate dialogs, idle lock, and Focus Trap Escape handling', async () => {
    const { adapter, calls } = makeAdapter();
    const user = await openSettingsScreen(adapter);

    const idleInput = screen.getByLabelText('القفل التلقائي عند عدم الاستخدام (دقائق، 0 = معطّل)');
    await user.clear(idleInput);
    await user.type(idleInput, '20');
    await user.click(screen.getByRole('button', { name: 'حفظ' }));
    await screen.findByText('تم ضبط القفل التلقائي على 20 دقيقة');

    // Open rotate passphrase modal & close with Escape
    await user.click(screen.getByRole('button', { name: 'تغيير عبارة المرور' }));
    expect(await screen.findByRole('dialog')).toBeTruthy();
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());

    // Lock vault -> unlocks button appears -> unlock modal tests bad then good passphrase
    await user.click(screen.getByRole('button', { name: 'قفل الآن' }));
    await screen.findByText('تم قفل الخزنة');
    await user.click(await screen.findByRole('button', { name: 'فتح الخزنة بعبارة المرور' }));

    const unlockDialog = await screen.findByRole('dialog');
    await user.type(within(unlockDialog).getByLabelText('عبارة المرور *'), 'wrong');
    await user.click(within(unlockDialog).getByRole('button', { name: 'فتح' }));
    await within(unlockDialog).findByText('عبارة المرور غير صحيحة');

    const passInput = within(unlockDialog).getByLabelText('عبارة المرور *');
    await user.clear(passInput);
    await user.type(passInput, 'correct-pass');
    await user.click(within(unlockDialog).getByRole('button', { name: 'فتح' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await screen.findByText('تم فتح الخزنة');

    expect(calls.some((c) => c.method === 'lock_encryption')).toBe(true);
    expect(calls.some((c) => c.method === 'unlock_encryption')).toBe(true);
  });

  it('runs backup center (.zip verify, .ceb in-app passphrase check, audit export) without window.prompt', async () => {
    const promptSpy = vi.spyOn(window, 'prompt');
    const pickOpenFileImpl = vi
      .fn()
      .mockResolvedValueOnce({ source_path: 'uploads/plain.zip', filename: 'plain.zip' })
      .mockResolvedValueOnce({ source_path: 'uploads/vault.ceb', filename: 'vault.ceb' });
    const triggerStagedDownloadImpl = vi.fn(async () => undefined);
    const { adapter, calls } = makeAdapter({
      pickOpenFileImpl,
      triggerStagedDownloadImpl,
    });
    const user = await openSettingsScreen(adapter);

    await user.click(screen.getByRole('button', { name: 'مركز النسخ الاحتياطي والتدقيق' }));
    const dialog = await screen.findByRole('dialog');

    await user.click(within(dialog).getByRole('button', { name: /إنشاء وتنزيل نسخة احتياطية كاملة/ }));
    await within(dialog).findByText('تم إنشاء النسخة المشفّرة (4.0 KB)');
    expect(triggerStagedDownloadImpl).toHaveBeenCalledWith('downloads/backup.ceb');

    await user.click(within(dialog).getByRole('button', { name: /فحص سلامة ملف نسخة احتياطية/ }));
    await within(dialog).findByText(/اجتازت النسخة فحص الاستعادة المعزولة/);

    // Second pick is .ceb -> renders in-app passphrase prompt inside BackupDialog
    await user.click(within(dialog).getByRole('button', { name: /فحص سلامة ملف نسخة احتياطية/ }));
    const cebInput = await within(dialog).findByLabelText(/أدخل عبارة مرور النسخة المشفّرة/);
    await user.type(cebInput, 'vault-secret');
    await user.click(within(dialog).getByRole('button', { name: 'فحص الاستعادة' }));
    await within(dialog).findByText('نجح اختبار الاستعادة المعزولة للنسخة المشفّرة (7 ملف)');

    await user.click(within(dialog).getByRole('button', { name: /تصدير سجل التدقيق الكامل/ }));
    await within(dialog).findByText('تم تصدير سجل التدقيق');
    expect(triggerStagedDownloadImpl).toHaveBeenCalledWith('downloads/audit.json');
    expect(promptSpy).not.toHaveBeenCalled();
    expect(
      calls.some(
        (c) => c.method === 'backup_restore_check' && c.params.passphrase === 'vault-secret',
      ),
    ).toBe(true);

    promptSpy.mockRestore();
  });

  it('handles library template report modal, import warnings, restore confirmation, and anchor scroll from Models', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');
    const scrollIntoViewSpy = vi.fn();
    HTMLElement.prototype.scrollIntoView = scrollIntoViewSpy;

    const pickOpenFileImpl = vi.fn(async () => ({
      source_path: 'uploads/office.docx',
      filename: 'office.docx',
    }));
    const { adapter, calls } = makeAdapter({ pickOpenFileImpl });
    const user = await openSettingsScreen(adapter);

    await user.click(screen.getByRole('button', { name: 'فحص' }));
    const reportDialog = await screen.findByRole('dialog');
    expect(within(reportDialog).getByText('تقرير القالب: acte')).toBeTruthy();
    await user.click(within(reportDialog).getByRole('button', { name: 'إغلاق' }));

    await user.click(screen.getByRole('button', { name: 'استيراد قالب معدّل' }));
    await screen.findByText('تم تفعيل قالب المكتب لـ«العقد الرسمي» (تأكد من الحقل [التاريخ])');

    // Restore default template uses accessible confirm dialog, NOT window.confirm
    await user.click(screen.getByRole('button', { name: 'استعادة الافتراضي' }));
    const confirmDialog = await screen.findByRole('alertdialog');
    await user.click(within(confirmDialog).getByRole('button', { name: 'استعادة الافتراضي' }));
    await screen.findByText('تمت استعادة القالب الافتراضي');
    expect(confirmSpy).not.toHaveBeenCalled();

    // Navigate to Models, click library banner link back to Settings -> scrolls to #settingsLibrarySection
    await user.click(screen.getByRole('button', { name: 'إدارة نماذج العقود' }));
    await screen.findByRole('heading', { name: 'نماذج العقود' });
    await user.click(screen.getByRole('button', { name: 'القوالب المرجعية في الإعدادات' }));
    await screen.findByRole('heading', { name: 'مكتبة القوالب وتخصيصها' });
    expect(scrollIntoViewSpy).toHaveBeenCalled();

    // Re-run health check & library install
    await user.click(screen.getByRole('button', { name: 'إعادة الفحص' }));
    await screen.findByText('تم تحديث فحص الصحة وجرد البيانات الشخصية');
    expect(calls.some((c) => c.method === 'health_check')).toBe(true);

    confirmSpy.mockRestore();
  });

  it('shows query error state and recovers cleanly on retry', async () => {
    let failSettings = true;
    const { adapter } = makeAdapter({
      overrideCall: async (method, _params, defaultImpl) => {
        if (method === 'settings' && failSettings) {
          throw new Error('تعذّر قراءة الإعدادات');
        }
        return defaultImpl();
      },
    });
    await openSettingsScreen(adapter);

    await screen.findByText('تعذّر قراءة الإعدادات');
    failSettings = false;
    fireEvent.click(screen.getByRole('button', { name: 'إعادة المحاولة' }));
    await screen.findByRole('heading', { name: 'هوية المكتب' });
  });
});
