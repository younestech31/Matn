import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../../api/bridge';
import { createCeApi } from '../../api/ceApi';
import type {
  CeDashboardResponse,
  CeMarkdownStatsResult,
  CeMetaResponse,
  CeModeleDetail,
  CeModeleSummary,
} from '../../api/ceTypes';
import { App } from '../../app/App';

function makeMeta(): CeMetaResponse {
  return {
    contract: { api_version: '1.0' },
    states: [{ key: 'DEPOSIT', label: 'إيداع' }],
    act_types: ['بيع عقار', 'إيجار سكني'],
    modeles: [{ id: 1 }, { id: 2 }],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };
}

function makeDashboard(): CeDashboardResponse {
  return {
    identity: { complete: true, name_ar: 'مكتب التوثيق', wilaya: 'الجزائر' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 0, with_missing: 0, stale: 0 },
    modeles_count: 2,
    parity: { observed_rows: 26, official_files: 17, installed: 17, all_identical: true },
    audit: { ok: true },
    numbering: { ok: true },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [{ id: 1 }],
  };
}

function makeInitialModels(): CeModeleDetail[] {
  return [
    {
      id: 1,
      label: 'نموذج بيع عقار قياسي',
      type_label: 'بيع عقار',
      source: 'default',
      clause_count: 3,
      variable_count: 5,
      variables: ['البائع', 'المشتري', 'الثمن', 'الموقع', 'المساحة'],
      drafts_count: 2,
      markdown: '# تمهيد\nبين [البائع] و[المشتري].\n\n# الثمن\n[الثمن]\n',
    },
    {
      id: 2,
      label: 'عقد إيجار محلي بسيط',
      type_label: 'إيجار سكني',
      source: 'local',
      clause_count: 1,
      variable_count: 0,
      variables: [],
      drafts_count: 0,
      markdown: '# التزامات\nنص بدون متغيرات.\n',
    },
  ];
}

function toSummary(item: CeModeleDetail): CeModeleSummary {
  return {
    id: item.id,
    label: item.label,
    type_label: item.type_label,
    source: item.source,
    clause_count: item.clause_count,
    variable_count: item.variable_count,
    variables: item.variables,
    drafts_count: item.drafts_count,
  };
}

function makeAdapter(options?: {
  initialModels?: CeModeleDetail[];
  overrideCall?: (
    method: string,
    params: Record<string, unknown>,
    defaultImpl: () => Promise<unknown>,
  ) => Promise<unknown>;
}): MatnBridgeAdapter {
  let models = options?.initialModels ? [...options.initialModels] : makeInitialModels();
  let nextId = 10;

  const callImpl = async (method: string, params: Record<string, unknown> = {}) => {
    const runDefault = async (): Promise<unknown> => {
      if (method === 'meta') {
        return {
          ...makeMeta(),
          modeles: models.map((m) => ({ id: m.id, label: m.label })),
        };
      }
      if (method === 'dashboard') {
        return { ...makeDashboard(), modeles_count: models.length };
      }
      if (method === 'modeles_list') {
        const query = String(params.query ?? '').trim();
        const typeLabel = String(params.type_label ?? '').trim();
        const filtered = models.filter((m) => {
          if (typeLabel && m.type_label !== typeLabel) return false;
          if (query) {
            const hay = `${m.label} ${m.markdown} ${(m.variables ?? []).join(' ')}`;
            if (!hay.includes(query)) return false;
          }
          return true;
        });
        return { rows: filtered.map(toSummary) };
      }
      if (method === 'modele_get') {
        const id = Number(params.modele_id);
        const found = models.find((m) => m.id === id);
        if (!found) throw new Error('النموذج غير موجود');
        return { ...found };
      }
      if (method === 'modele_create') {
        const label = String(params.label ?? '').trim();
        const typeLabel = String(params.type_label ?? 'عام').trim();
        const markdown = String(params.markdown ?? '');
        if (!label) throw new Error('يرجى إدخال اسم النموذج');
        const created: CeModeleDetail = {
          id: nextId++,
          label,
          type_label: typeLabel,
          source: 'local',
          clause_count: 3,
          variable_count: 4,
          variables: ['الطرف الأول', 'الطرف الثاني', 'موضوع العقد', 'اسم المتغير'],
          drafts_count: 0,
          markdown,
        };
        models = [created, ...models];
        return { modele: created, modeles: models.map(toSummary) };
      }
      if (method === 'modele_update') {
        const id = Number(params.modele_id);
        const existing = models.find((m) => m.id === id);
        if (!existing) throw new Error('النموذج غير موجود');
        const updated: CeModeleDetail = {
          ...existing,
          label: String(params.label ?? existing.label),
          type_label: String(params.type_label ?? existing.type_label),
          markdown: String(params.markdown ?? existing.markdown),
        };
        models = models.map((m) => (m.id === id ? updated : m));
        return { modele: updated, modeles: models.map(toSummary) };
      }
      if (method === 'modele_duplicate') {
        const id = Number(params.modele_id);
        const src = models.find((m) => m.id === id);
        if (!src) throw new Error('النموذج غير موجود');
        const copy: CeModeleDetail = {
          ...src,
          id: nextId++,
          label: `${src.label} (نسخة)`,
          source: 'local',
          drafts_count: 0,
        };
        models = [copy, ...models];
        return { modele: copy, modeles: models.map(toSummary) };
      }
      if (method === 'modele_delete') {
        const id = Number(params.modele_id);
        const src = models.find((m) => m.id === id);
        if (!src) throw new Error('النموذج غير موجود');
        if ((src.drafts_count ?? 0) > 0) {
          throw new Error(`لا يمكن حذف النموذج لأنه مرتبط بـ ${src.drafts_count} مسوّدات`);
        }
        models = models.filter((m) => m.id !== id);
        return { modeles: models.map(toSummary) };
      }
      if (method === 'markdown_stats') {
        const md = String(params.markdown ?? '');
        const res: CeMarkdownStatsResult = {
          clause_count: md.includes('عنوان البند الجديد') ? 3 : 2,
          variable_count: md.includes('اسم المتغير') ? 4 : 3,
          variables: [],
        };
        return res;
      }
      if (method === 'settings') {
        return {
          office: {},
          identity: { complete: false },
          followup_settings: { stale_days: 7, reminder_days: 3, channel: 'هاتف' },
          system: { db_bytes: 0 },
          encryption: {},
          license: { status: 'unlicensed' },
          docs_policies: [],
        };
      }
      if (method === 'library') {
        return { parity: {}, rows: [] };
      }
      throw new Error(`Unexpected method: ${method}`);
    };

    if (options?.overrideCall) {
      return options.overrideCall(method, params, runDefault);
    }
    return runDefault();
  };

  return {
    transportKind: () => 'qwebchannel',
    isQt: () => true,
    transportLabel: () => 'وضع سطح المكتب (QWebChannel)',
    setOnUnauthorized: () => {},
    call: vi.fn(callImpl) as MatnBridgeAdapter['call'],
    authStatus: vi.fn(async () => ({
      ok: true,
      required: false,
      authenticated: true,
      needsSetup: false,
      desktop: true,
    })),
    setupAuth: vi.fn(async () => ({ ok: true, token: 'tok' })),
    loginAuth: vi.fn(async () => ({ ok: true, token: 'tok' })),
    logoutAuth: vi.fn(async () => {}),
    pickOpenFile: vi.fn(async () => null),
    pickSaveFile: vi.fn(async () => null),
    triggerStagedDownload: vi.fn(async () => {}),
    saveGeneratedFile: vi.fn(async () => ({ cancelled: true })),
  };
}

describe('Matn Models Screen & Dialogs (Phase 2.3)', () => {
  it('renders separation banner, 7-column models table, error retry, and settings library navigation', async () => {
    let failFirstList = true;
    const adapter = makeAdapter({
      overrideCall: async (method, _params, defaultImpl) => {
        if (method === 'modeles_list' && failFirstList) {
          failFirstList = false;
          throw new Error('تعذر جلب النماذج مؤقتًا');
        }
        return defaultImpl();
      },
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());

    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'نماذج العقود' })).toBeTruthy());
    expect(screen.getByText(/فصل واضح بين المفهومين:/)).toBeTruthy();

    await waitFor(() => {
      expect(screen.getByText('تعذر جلب النماذج مؤقتًا')).toBeTruthy();
    });
    await user.click(screen.getByRole('button', { name: 'إعادة المحاولة' }));

    const table = await screen.findByRole('table');
    expect(within(table).getByText('نموذج بيع عقار قياسي')).toBeTruthy();
    expect(within(table).getByText('البائع · المشتري · الثمن · الموقع …')).toBeTruthy();
    expect(within(table).getByText('افتراضي')).toBeTruthy();
    expect(within(table).getByText('عقد إيجار محلي بسيط')).toBeTruthy();
    expect(within(table).getByText('بلا متغيرات')).toBeTruthy();
    expect(within(table).getByText('محلي')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'القوالب المرجعية في الإعدادات' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'الإعدادات والتدقيق' })).toBeTruthy();
    });
    expect(screen.getByRole('heading', { name: 'مكتبة القوالب وتخصيصها' })).toBeTruthy();
  });

  it('filters via Python modeles_list and persists modelsFilter across navigation', async () => {
    const adapter = makeAdapter();
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());
    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByText('نموذج بيع عقار قياسي')).toBeTruthy());

    await user.type(screen.getByLabelText('بحث في نماذج العقود'), 'بيع{enter}');
    await user.selectOptions(screen.getByLabelText('تصفية حسب نوع العقد'), 'بيع عقار');

    await waitFor(() => {
      expect(screen.queryByText('عقد إيجار محلي بسيط')).toBeNull();
      expect(screen.getByText('نموذج بيع عقار قياسي')).toBeTruthy();
    });

    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());

    const callSpy = adapter.call as ReturnType<typeof vi.fn>;
    const callsBeforeReturn = callSpy.mock.calls.length;

    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'نماذج العقود' })).toBeTruthy());

    expect((screen.getByLabelText('بحث في نماذج العقود') as HTMLInputElement).value).toBe('بيع');
    expect((screen.getByLabelText('تصفية حسب نوع العقد') as HTMLSelectElement).value).toBe('بيع عقار');

    await user.click(screen.getByRole('button', { name: 'تحديث' }));
    await waitFor(() => {
      const postReturnListCalls = callSpy.mock.calls
        .slice(callsBeforeReturn)
        .filter((args) => args[0] === 'modeles_list');
      expect(postReturnListCalls.length).toBeGreaterThanOrEqual(1);
      const lastCall = postReturnListCalls[postReturnListCalls.length - 1];
      expect(lastCall[1]).toEqual({ query: 'بيع', type_label: 'بيع عقار' });
    });
  });

  it('validates required inputs, traps focus, inserts clause/variable with live markdown_stats, and creates a model', async () => {
    const adapter = makeAdapter();
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());
    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByRole('table')).toBeTruthy());

    const newBtn = screen.getByRole('button', { name: 'نموذج عقد جديد' });
    await user.click(newBtn);

    const dialog = await screen.findByRole('dialog');
    const labelInput = within(dialog).getByLabelText(/اسم النموذج/) as HTMLInputElement;
    const mdArea = within(dialog).getByLabelText('نص النموذج وبنوده') as HTMLTextAreaElement;
    expect(labelInput.required).toBe(true);
    expect(mdArea.required).toBe(true);
    expect(document.activeElement).toBe(labelInput);

    await waitFor(() => {
      expect(within(dialog).getByText('2 بند · 3 متغير فريد')).toBeTruthy();
    });

    // Submitting with empty label must not invoke modele_create
    const submitBtn = within(dialog).getByRole('button', { name: 'حفظ النموذج الجديد' });
    fireEvent.click(submitBtn);
    const callSpy = adapter.call as ReturnType<typeof vi.fn>;
    expect(callSpy.mock.calls.filter((args) => args[0] === 'modele_create')).toHaveLength(0);

    // Focus Trap: Tab from Cancel wraps to Close button; Shift+Tab from Close wraps to Cancel; Escape closes and restores focus
    const closeBtn = within(dialog).getByRole('button', { name: 'إغلاق النافذة' });
    const cancelBtn = within(dialog).getByRole('button', { name: 'إلغاء' });
    cancelBtn.focus();
    fireEvent.keyDown(document, { key: 'Tab' });
    expect(document.activeElement).toBe(closeBtn);
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(cancelBtn);

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(document.activeElement).toBe(newBtn);

    // Reopen and insert clause + variable + save
    await user.click(newBtn);
    const reopenedDialog = await screen.findByRole('dialog');
    await user.type(within(reopenedDialog).getByLabelText(/اسم النموذج/), 'عقد مكتب مخصص');
    await user.click(within(reopenedDialog).getByRole('button', { name: '+ بند' }));
    await user.click(within(reopenedDialog).getByRole('button', { name: '+ [متغير]' }));

    await waitFor(() => {
      expect(within(reopenedDialog).getByText('3 بند · 4 متغير فريد')).toBeTruthy();
    });

    await user.click(within(reopenedDialog).getByRole('button', { name: 'حفظ النموذج الجديد' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(screen.getByText('تم إنشاء نموذج العقد وحفظه')).toBeTruthy();
      expect(screen.getByText('عقد مكتب مخصص')).toBeTruthy();
    });
  });

  it('edits via modele_get + modele_update, duplicates, and deletes via accessible confirmation dialog', async () => {
    const adapter = makeAdapter();
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());
    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByText('عقد إيجار محلي بسيط')).toBeTruthy());

    // Edit existing model
    await user.click(screen.getByRole('button', { name: 'تحرير عقد إيجار محلي بسيط' }));
    const editDialog = await screen.findByRole('dialog');
    const editLabel = within(editDialog).getByLabelText(/اسم النموذج/) as HTMLInputElement;
    expect(editLabel.value).toBe('عقد إيجار محلي بسيط');
    await user.clear(editLabel);
    await user.type(editLabel, 'عقد إيجار محدّث');
    await user.click(within(editDialog).getByRole('button', { name: 'حفظ التعديلات على النموذج' }));

    await waitFor(() => {
      expect(screen.getByText('تم تحديث نموذج العقد')).toBeTruthy();
      expect(screen.getByText('عقد إيجار محدّث')).toBeTruthy();
    });

    // Duplicate model
    await user.click(screen.getByRole('button', { name: 'نسخ عقد إيجار محدّث' }));
    await waitFor(() => {
      expect(screen.getByText('تم نسخ نموذج العقد')).toBeTruthy();
      expect(screen.getByText('عقد إيجار محدّث (نسخة)')).toBeTruthy();
    });

    // Delete: Cancel does NOT call modele_delete
    await user.click(screen.getByRole('button', { name: 'حذف عقد إيجار محدّث (نسخة)' }));
    const confirmCancelDlg = await screen.findByRole('alertdialog');
    expect(
      within(confirmCancelDlg).getByText('هل تريد حذف هذا النموذج؟ لا تتأثر قوالب Word المرجعية أبدًا.'),
    ).toBeTruthy();
    await user.click(within(confirmCancelDlg).getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
    expect(screen.getByText('عقد إيجار محدّث (نسخة)')).toBeTruthy();

    // Delete unlinked model: Confirm removes it
    await user.click(screen.getByRole('button', { name: 'حذف عقد إيجار محدّث (نسخة)' }));
    const confirmDeleteDlg = await screen.findByRole('alertdialog');
    await user.click(within(confirmDeleteDlg).getByRole('button', { name: 'تأكيد الحذف' }));
    await waitFor(() => {
      expect(screen.getByText('تم حذف نموذج العقد')).toBeTruthy();
      expect(screen.queryByText('عقد إيجار محدّث (نسخة)')).toBeNull();
    });

    // Delete linked model: Python rejects and error shows in UI alert banner
    await user.click(screen.getByRole('button', { name: 'حذف نموذج بيع عقار قياسي' }));
    const confirmLinkedDlg = await screen.findByRole('alertdialog');
    await user.click(within(confirmLinkedDlg).getByRole('button', { name: 'تأكيد الحذف' }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeTruthy();
      expect(screen.getByText('لا يمكن حذف النموذج لأنه مرتبط بـ 2 مسوّدات')).toBeTruthy();
    });
  });

  it('shows empty state when no models match filter', async () => {
    const adapter = makeAdapter({ initialModels: [] });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());
    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));

    await waitFor(() => {
      expect(
        screen.getByText('لا توجد نماذج عقود مطابقة. انقر «نموذج عقد جديد» أو احفظ صياغة من محرر الملف.'),
      ).toBeTruthy();
    });
  });

  it('inserts [اسم المتغير] at end when textarea is untouched, at manual selection/caret, and after + بند while updating markdown_stats', async () => {
    const adapter = makeAdapter();
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy());
    await user.click(screen.getByRole('button', { name: 'نماذج العقود' }));
    await waitFor(() => expect(screen.getByRole('table')).toBeTruthy());

    // 1. Open new model (focus starts on label input, textarea never touched) -> + [متغير] appends at end and selects inner name
    await user.click(screen.getByRole('button', { name: 'نموذج عقد جديد' }));
    const createDialog = await screen.findByRole('dialog');
    const createArea = within(createDialog).getByLabelText('نص النموذج وبنوده') as HTMLTextAreaElement;
    const labelInput = within(createDialog).getByLabelText(/اسم النموذج/) as HTMLInputElement;
    expect(document.activeElement).toBe(labelInput);

    const initialCreateValue = createArea.value;
    await user.click(within(createDialog).getByRole('button', { name: '+ [متغير]' }));

    expect(createArea.value).toBe(`${initialCreateValue}[اسم المتغير]`);
    expect(createArea.value.startsWith('[اسم المتغير]')).toBe(false);
    expect(document.activeElement).toBe(createArea);
    expect(createArea.value.slice(createArea.selectionStart, createArea.selectionEnd)).toBe('اسم المتغير');
    await waitFor(() => {
      expect(within(createDialog).getByText('2 بند · 4 متغير فريد')).toBeTruthy();
    });

    // 2. + بند appends clause, moves cursor to end, and subsequent + [متغير] appends after the new clause
    await user.click(within(createDialog).getByRole('button', { name: '+ بند' }));
    expect(createArea.value.endsWith('# عنوان البند الجديد\nنص البند مع [اسم المتغير].\n')).toBe(true);
    expect(createArea.selectionStart).toBe(createArea.value.length);
    expect(createArea.selectionEnd).toBe(createArea.value.length);

    const afterClauseValue = createArea.value;
    await user.click(within(createDialog).getByRole('button', { name: '+ [متغير]' }));
    expect(createArea.value).toBe(`${afterClauseValue}[اسم المتغير]`);
    expect(createArea.value.slice(createArea.selectionStart, createArea.selectionEnd)).toBe('اسم المتغير');
    await waitFor(() => {
      expect(within(createDialog).getByText('3 بند · 4 متغير فريد')).toBeTruthy();
    });

    await user.click(within(createDialog).getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());

    // 3. Edit existing model: manually position selection inside textarea -> replaces selection even after blur
    await user.click(screen.getByRole('button', { name: 'تحرير عقد إيجار محلي بسيط' }));
    const editDialog = await screen.findByRole('dialog');
    const editArea = within(editDialog).getByLabelText('نص النموذج وبنوده') as HTMLTextAreaElement;
    expect(editArea.value).toBe('# التزامات\nنص بدون متغيرات.\n');

    const replaceStart = editArea.value.indexOf('بدون');
    const replaceEnd = replaceStart + 'بدون'.length;
    editArea.focus();
    editArea.setSelectionRange(replaceStart, replaceEnd);
    fireEvent.select(editArea);
    fireEvent.blur(editArea);

    await user.click(within(editDialog).getByRole('button', { name: '+ [متغير]' }));
    expect(editArea.value).toBe('# التزامات\nنص [اسم المتغير] متغيرات.\n');
    expect(editArea.value.slice(editArea.selectionStart, editArea.selectionEnd)).toBe('اسم المتغير');
    await waitFor(() => {
      expect(within(editDialog).getByText('2 بند · 4 متغير فريد')).toBeTruthy();
    });
  });
});
