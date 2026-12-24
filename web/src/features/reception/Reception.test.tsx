import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../../api/bridge';
import { createCeApi } from '../../api/ceApi';
import type {
  CeDashboardResponse,
  CeDepotDetailResponse,
  CeMetaResponse,
  CeSearchDepotsResponse,
} from '../../api/ceTypes';
import { App } from '../../app/App';

function makeMeta(): CeMetaResponse {
  return {
    contract: { api_version: '1.0' },
    states: [
      { key: 'DEPOSIT', label: 'إيداع' },
      { key: 'DRAFTED', label: 'محرَّر' },
      { key: 'APPROVED', label: 'معتمد' },
    ],
    act_types: ['بيع عقار', 'إيجار سكني'],
    modeles: [{ id: 1 }],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };
}

function makeDashboard(): CeDashboardResponse {
  return {
    identity: { complete: true, name_ar: 'مكتب الاختبار', wilaya: 'وهران' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 2, with_missing: 1, stale: 0 },
    modeles_count: 1,
    parity: { observed_rows: 26, official_files: 17, installed: 17, all_identical: true },
    audit: { ok: true },
    numbering: { ok: true },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [{ id: 10 }, { id: 11 }],
  };
}

function makeSearchResponse(): CeSearchDepotsResponse {
  return {
    overview: { total: 3, with_missing: 1, stale: 0 },
    rows: [
      {
        id: 10,
        ref_no: '10',
        year: 2026,
        party1: 'محمد أمين',
        party2: 'خالد سعيد',
        type_label: 'بيع عقار',
        declared_value: 2500000,
        received_at: '2026-12-20T09:15:00',
        state: 'APPROVED',
        state_label: 'معتمد',
        missing_count: 0,
        docs_completeness: {
          status: 'user_confirmed',
          label: 'الملف مستكمل حسب تأكيد المستخدم',
        },
        acte: { id: 5, repertoire: '14/2026' },
      },
      {
        id: 11,
        ref_no: '11',
        year: 2026,
        party1: 'نورة بلقاسم',
        party2: '',
        type_label: 'إيجار سكني',
        declared_value: 35000.5,
        received_at: '2026-12-21T10:00:00',
        state: 'DRAFTED',
        state_label: 'محرَّر',
        missing_count: 1,
        docs_completeness: {
          status: 'has_attachments',
          label: 'توجد وثائق مرفقة',
        },
        acte: null,
      },
      {
        id: 12,
        ref_no: '12',
        year: 2026,
        party1: 'علي قاسم',
        type_label: '',
        declared_value: null,
        received_at: '',
        state: 'DEPOSIT',
        state_label: 'إيداع',
        missing_count: 2,
        acte: null,
      },
    ],
  };
}

function makeDepotDetail(depotId = 10): CeDepotDetailResponse {
  return {
    depot: {
      id: depotId,
      ref_no: '10',
      year: 2026,
      party1: 'محمد أمين',
      state: 'APPROVED',
    },
    docs_completeness: {
      status: 'user_confirmed',
      label: 'الملف مستكمل حسب تأكيد المستخدم',
    },
    followups: [
      {
        id: 1,
        kind: 'call',
        contact: 'محمد أمين',
        note: 'تم إعلام الطرف بالموعد',
        created_at: '2026-12-22T11:30:00',
      },
    ],
  };
}

function makeAdapter(
  handler: (method: string, params?: Record<string, unknown>) => Promise<unknown>,
): MatnBridgeAdapter {
  return {
    transportKind: () => 'qwebchannel',
    isQt: () => true,
    transportLabel: () => 'وضع سطح المكتب (QWebChannel)',
    setOnUnauthorized: () => {},
    call: vi.fn(handler) as MatnBridgeAdapter['call'],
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

async function openReceptionScreen(user: ReturnType<typeof userEvent.setup>) {
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
  });
  await user.click(screen.getByRole('button', { name: 'الاستقبال' }));
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'الاستقبال والمتابعة' })).toBeTruthy();
  });
}

describe('Reception screen (Phase 2.2) & Dialog Focus Trap', () => {
  it('renders all depot rows, formatted values, repertoire, docs completeness tags, and state tags', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') return makeSearchResponse();
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);

    await waitFor(() => {
      expect(screen.getByText('#10/2026')).toBeTruthy();
    });

    expect(screen.getByText('فهرس: 14/2026')).toBeTruthy();
    expect(screen.getByText('محمد أمين')).toBeTruthy();
    expect(screen.getByText('خالد سعيد')).toBeTruthy();
    expect(screen.getByText('2,500,000')).toBeTruthy();
    expect(screen.getByText('35,000.5')).toBeTruthy();
    expect(screen.getByText('2026-12-20')).toBeTruthy();
    expect(screen.getByText('الملف مستكمل حسب تأكيد المستخدم').className).toContain('ok');
    expect(screen.getByText('توجد وثائق مرفقة').className).toContain('gold');
    expect(screen.getByText('لا توجد وثائق مرفقة')).toBeTruthy();
    expect(screen.getByText('بنواقص فقط (1)')).toBeTruthy();
    const table = screen.getByRole('table');
    expect(within(table).getByText('معتمد').className).toContain('ok');
    expect(within(table).getByText('محرَّر').className).toContain('warn');
    expect(adapter.call).toHaveBeenCalledWith('search_depots', {
      query: '',
      state: '',
      only_missing: false,
      limit: 200,
    });
  });

  it('applies query, state select, Enter key, and only_missing filters via Python search_depots', async () => {
    const searchCalls: Array<Record<string, unknown>> = [];
    const adapter = makeAdapter(async (method, params) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') {
        searchCalls.push(params ?? {});
        return makeSearchResponse();
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);
    await waitFor(() => expect(screen.getByText('#10/2026')).toBeTruthy());

    await user.selectOptions(screen.getByLabelText('تصفية حسب المرحلة'), 'DRAFTED');
    await waitFor(() => {
      expect(searchCalls[searchCalls.length - 1]).toEqual({
        query: '',
        state: 'DRAFTED',
        only_missing: false,
        limit: 200,
      });
    });

    await user.click(screen.getByRole('checkbox', { name: /بنواقص فقط/ }));
    await waitFor(() => {
      expect(searchCalls[searchCalls.length - 1]).toEqual({
        query: '',
        state: 'DRAFTED',
        only_missing: true,
        limit: 200,
      });
    });

    const input = screen.getByLabelText('بحث في الملفات');
    await user.type(input, '  نورة  {Enter}');
    await waitFor(() => {
      expect(searchCalls[searchCalls.length - 1]).toEqual({
        query: 'نورة',
        state: 'DRAFTED',
        only_missing: true,
        limit: 200,
      });
    });
  });

  it('shows empty state, error notice with retry, and opens editor with selected depot id', async () => {
    let mode: 'error' | 'empty' | 'ok' = 'error';
    const adapter = makeAdapter(async (method, params) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') {
        if (mode === 'error') throw new Error('تعذّر البحث في الملفات');
        if (mode === 'empty') return { rows: [], overview: { total: 0, with_missing: 0, stale: 0 } };
        return makeSearchResponse();
      }
      if (method === 'depot_detail') return makeDepotDetail(Number(params?.depot_id));
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);

    await waitFor(() => {
      expect(screen.getByText('تعذّر البحث في الملفات')).toBeTruthy();
    });

    mode = 'empty';
    await user.click(screen.getByRole('button', { name: 'إعادة المحاولة' }));
    await waitFor(() => {
      expect(screen.getByText('لا توجد ملفات مطابقة للبحث الحالي.')).toBeTruthy();
    });

    mode = 'ok';
    await user.click(screen.getByRole('button', { name: 'تحديث' }));
    await waitFor(() => {
      expect(screen.getByText('#10/2026')).toBeTruthy();
    });

    const openButtons = screen.getAllByRole('button', { name: 'فتح' });
    await user.click(openButtons[0]);
    await waitFor(() => {
      expect((screen.getByLabelText('اختر ملف العقد') as HTMLSelectElement).value).toBe('10');
    });
    expect(screen.getByText('فهرس البنود')).toBeTruthy();
  });

  it('opens FollowupDialog, traps keyboard focus, logs followup via Python, and restores focus', async () => {
    let lastFollowup: Record<string, unknown> | null = null;
    const adapter = makeAdapter(async (method, params) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') return makeSearchResponse();
      if (method === 'depot_detail') return makeDepotDetail(Number(params?.depot_id));
      if (method === 'log_followup') {
        lastFollowup = params ?? {};
        return { followup_id: 99 };
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);
    await waitFor(() => expect(screen.getByText('#10/2026')).toBeTruthy());

    const followupButtons = screen.getAllByRole('button', { name: 'متابعة' });
    await user.click(followupButtons[0]);

    const dialog = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(dialog).getByText('متابعة الملف #10')).toBeTruthy();
    });
    expect(within(dialog).getByText('السجل (1)')).toBeTruthy();
    expect(within(dialog).getByText('تم إعلام الطرف بالموعد')).toBeTruthy();

    // Verify Focus Trap inside FollowupDialog: Tab wraps from last button to first close button
    const closeIconBtn = within(dialog).getByRole('button', { name: 'إغلاق النافذة' });
    const footerCloseBtn = within(dialog).getByRole('button', { name: 'إغلاق' });
    footerCloseBtn.focus();
    await user.tab();
    expect(document.activeElement).toBe(closeIconBtn);

    await user.tab({ shift: true });
    expect(document.activeElement).toBe(footerCloseBtn);

    await user.type(within(dialog).getByLabelText('ملاحظات المتابعة'), 'تأكيد الحضور');
    await user.click(within(dialog).getByRole('button', { name: 'إضافة سجل متابعة' }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(lastFollowup).toEqual({
      depot_id: 10,
      kind: 'call',
      contact: 'محمد أمين',
      note: 'تأكيد الحضور',
      next_action_at: '',
      channel: 'هاتف',
    });
    expect(screen.getByText('تم تسجيل المتابعة')).toBeTruthy();
    expect(document.activeElement).toBe(followupButtons[0]);
  });

  it('traps Tab and Shift+Tab inside NewDepotDialog, closes on Escape, and restores opener focus', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') return makeSearchResponse();
      if (method === 'security_status') return { locked: false };
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);

    const newDepotTrigger = screen.getByRole('button', { name: 'إيداع جديد' });
    await user.click(newDepotTrigger);

    const dialog = await screen.findByRole('dialog');
    await waitFor(() => {
      expect(within(dialog).getByLabelText('الطرف الأول *')).toBeTruthy();
    });

    const firstFocusable = within(dialog).getByRole('button', { name: 'إغلاق النافذة' });
    const lastFocusable = within(dialog).getByRole('button', { name: 'إلغاء' });

    // Initial focus lands on party1 input
    expect(document.activeElement).toBe(within(dialog).getByLabelText('الطرف الأول *'));

    // Shift+Tab from first focusable wraps to last focusable inside dialog
    firstFocusable.focus();
    await user.tab({ shift: true });
    expect(document.activeElement).toBe(lastFocusable);

    // Tab from last focusable wraps back to first focusable inside dialog
    await user.tab();
    expect(document.activeElement).toBe(firstFocusable);

    // Escape closes dialog and restores focus to trigger button
    await user.keyboard('{Escape}');
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
    });
    expect(document.activeElement).toBe(newDepotTrigger);
  });

  it('prevents calling create_depot when party1 is empty due to required field validation', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') return makeSearchResponse();
      if (method === 'security_status') return { locked: false };
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);

    await user.click(screen.getByRole('button', { name: 'إيداع جديد' }));
    const dialog = await screen.findByRole('dialog');
    const party1Input = within(dialog).getByLabelText('الطرف الأول *') as HTMLInputElement;
    expect(party1Input.required).toBe(true);

    await user.click(within(dialog).getByRole('button', { name: 'إنشاء الملف' }));

    expect(adapter.call).not.toHaveBeenCalledWith('create_depot', expect.anything());
    expect(screen.getByRole('dialog')).toBeTruthy();
  });

  it('persists applied Reception filters (query, state, onlyMissing) when navigating to Dashboard and returning', async () => {
    const searchCalls: Array<Record<string, unknown>> = [];
    const adapter = makeAdapter(async (method, params) => {
      if (method === 'meta') return makeMeta();
      if (method === 'dashboard') return makeDashboard();
      if (method === 'search_depots') {
        searchCalls.push(params ?? {});
        return makeSearchResponse();
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await openReceptionScreen(user);
    await waitFor(() => expect(screen.getByText('#10/2026')).toBeTruthy());

    await user.type(screen.getByLabelText('بحث في الملفات'), 'أحمد');
    await user.selectOptions(screen.getByLabelText('تصفية حسب المرحلة'), 'APPROVED');
    await user.click(screen.getByRole('checkbox', { name: /بنواقص فقط/ }));
    await user.click(screen.getByRole('button', { name: 'بحث' }));

    const expectedFilter = {
      query: 'أحمد',
      state: 'APPROVED',
      only_missing: true,
      limit: 200,
    };
    await waitFor(() => {
      expect(searchCalls[searchCalls.length - 1]).toEqual(expectedFilter);
    });

    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
    });

    const countBeforeReturn = searchCalls.length;
    await user.click(screen.getByRole('button', { name: 'الاستقبال' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'الاستقبال والمتابعة' })).toBeTruthy();
    });

    expect((screen.getByLabelText('بحث في الملفات') as HTMLInputElement).value).toBe('أحمد');
    expect((screen.getByLabelText('تصفية حسب المرحلة') as HTMLSelectElement).value).toBe('APPROVED');
    expect((screen.getByRole('checkbox', { name: /بنواقص فقط/ }) as HTMLInputElement).checked).toBe(
      true,
    );
    expect(
      searchCalls
        .slice(countBeforeReturn)
        .every((c) => c.query === 'أحمد' && c.state === 'APPROVED' && c.only_missing === true),
    ).toBe(true);

    const callsAtReturn = searchCalls.length;
    await user.click(screen.getByRole('button', { name: 'تحديث' }));
    await waitFor(() => {
      expect(searchCalls.length).toBeGreaterThan(callsAtReturn);
    });
    expect(searchCalls[searchCalls.length - 1]).toEqual(expectedFilter);
  });
});
