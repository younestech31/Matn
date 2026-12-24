import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../../api/bridge';
import { createCeApi } from '../../api/ceApi';
import type { CeDashboardResponse, CeMetaResponse } from '../../api/ceTypes';
import { App } from '../../app/App';

function createMockMeta(): CeMetaResponse {
  return {
    contract: { api_version: '1.0' },
    states: [
      { key: 'DEPOSIT', label: 'إيداع' },
      { key: 'DRAFTED', label: 'محرَّر' },
      { key: 'APPROVED', label: 'معتمد' },
    ],
    act_types: ['بيع عقار', 'عقد إيجار'],
    modeles: [{ id: 1 }, { id: 2 }],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };
}

function createPopulatedDashboard(): CeDashboardResponse {
  return {
    identity: {
      complete: true,
      name_ar: 'مكتب الأستاذ التجريبي',
      wilaya: 'وهران',
    },
    work_queue: {
      total: 3,
      counts: { missing: 1, approve: 1, index: 1 },
      items: [
        {
          depot_id: 42,
          ref_no: '2026-042',
          party1: 'أحمد بن علي',
          party2: 'سالم مراد',
          state: 'DRAFTED',
          state_label: 'محرَّر',
          kind: 'approve',
          action: 'اعتماد النسخة الموقّعة',
          reason: 'بانتظار مراجعة التوقيع',
        },
      ],
    },
    approval_queue: {
      count: 2,
      ready: 1,
      rows: [
        {
          depot_id: 42,
          ref_no: '2026-042',
          party1: 'أحمد بن علي',
          type_label: 'بيع عقار',
          revision: 3,
          approvable: false,
          working_copy: { up_to_date: true },
          blocking: ['لم تُرفق شهادة الملكية الإلزامية'],
        },
        {
          depot_id: 43,
          ref_no: '2026-043',
          party1: 'كريم ناصر',
          type_label: 'عقد إيجار',
          revision: 1,
          approvable: true,
          working_copy: { up_to_date: true },
          blocking: [],
        },
      ],
    },
    drafts_ready: [
      {
        depot_id: 44,
        ref_no: '2026-044',
        party1: 'نادية عمر',
        headline: 'المسوّدة مكتملة وجاهزة لنسخة العمل',
      },
    ],
    reception: {
      total: 7,
      with_missing: 2,
      stale: 1,
    },
    modeles_count: 5,
    parity: {
      observed_rows: 26,
      official_files: 17,
      installed: 17,
      all_identical: true,
    },
    audit: { ok: true, message: 'ok' },
    numbering: { ok: false },
    compliance: {
      window_days: 30,
      at_risk: [
        {
          acte_id: 101,
          repertoire: '1/2026',
          days_elapsed: 45,
          registered: false,
          published: false,
          at_risk: true,
        },
      ],
      items: Array.from({ length: 8 }, (_, idx) => ({
        acte_id: 101 + idx,
        repertoire: `${idx + 1}/2026`,
        days_elapsed: idx === 0 ? 45 : 10,
        registered: idx === 1,
        published: idx === 1,
        at_risk: idx === 0,
      })),
    },
    depots: [{ id: 42, ref_no: '2026-042', party1: 'أحمد بن علي', state: 'DRAFTED' }],
  };
}

function createEmptyDashboard(): CeDashboardResponse {
  return {
    identity: { complete: false, name_ar: '', wilaya: '' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 0, with_missing: 0, stale: 0 },
    parity: { observed_rows: 26, official_files: 17, installed: 0, all_identical: false },
    audit: { ok: true },
    numbering: { ok: true },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [],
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

describe('Dashboard React screen (Phase 2.1)', () => {
  it('renders all 12 dashboard sections, KPIs, blocking reasons, and 6-item compliance cap', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return createMockMeta();
      if (method === 'dashboard') return createPopulatedDashboard();
      throw new Error(`Unexpected call: ${method}`);
    });

    render(<App api={createCeApi(adapter)} />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
    });

    expect(screen.getByText(/مكتب الأستاذ التجريبي — وهران/)).toBeTruthy();
    expect(screen.getByText('1 نواقص · 1 للاعتماد · 1 للفهرسة')).toBeTruthy();
    expect(screen.getByText('1 جاهز للاعتماد')).toBeTruthy();
    expect(screen.getByText('2 بنواقص · 1 متأخرة')).toBeTruthy();
    expect(screen.getByText('5')).toBeTruthy();
    expect(screen.getByText('17 / 17')).toBeTruthy();
    expect(screen.getByText('التدقيق: ✓ · الترقيم: ✗')).toBeTruthy();
    expect(screen.getByText('متصلة وسليمة')).toBeTruthy();
    expect(screen.getByText('ثغرة أو خلل')).toBeTruthy();
    expect(screen.getByText('26 نوعًا (17 مثبّت)')).toBeTruthy();

    // Approval queue & blocking reason & working_copy.up_to_date
    const approvalSection = screen.getByLabelText('مسوّدات بانتظار الاعتماد');
    expect(within(approvalSection).getAllByText(/نسخة العمل مطابقة/)).toHaveLength(2);
    expect(within(approvalSection).getByText('لم تُرفق شهادة الملكية الإلزامية')).toBeTruthy();
    expect(within(approvalSection).getByRole('button', { name: 'جاهز للاعتماد' })).toBeTruthy();
    expect(within(approvalSection).getByRole('button', { name: 'فتح المسوّدة' })).toBeTruthy();

    // Drafts ready
    const readySection = screen.getByLabelText('مسوّدات مكتملة وجاهزة');
    expect(within(readySection).getByText(/نادية عمر/)).toBeTruthy();

    // Compliance capped at 6 rows
    const compSection = screen.getByLabelText('مؤشرات الالتزام بالآجال');
    expect(within(compSection).getByText('1 في خطر')).toBeTruthy();
    expect(within(compSection).getAllByText(/فهرس:/).length).toBe(6);
    expect(within(compSection).getByText('متجاوز للأجل')).toBeTruthy();
    expect(within(compSection).getByText('منجَز')).toBeTruthy();
    expect(within(compSection).getAllByText('ضمن المهلة')).toHaveLength(4);

    // Exact Python limit preserved
    expect(adapter.call).toHaveBeenCalledWith('dashboard', { limit: 15 });
  });

  it('shows empty-database onboarding card, handles load_demo_data success and refresh', async () => {
    let loaded = false;
    let dashCalls = 0;
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return createMockMeta();
      if (method === 'dashboard') {
        dashCalls += 1;
        return loaded ? createPopulatedDashboard() : createEmptyDashboard();
      }
      if (method === 'load_demo_data') {
        loaded = true;
        return { depot_id: 1 };
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);

    await waitFor(() => {
      expect(screen.getByText('بداية المكتب النظيفة')).toBeTruthy();
    });
    expect(screen.getByText('قاعدة حقيقية فارغة')).toBeTruthy();
    expect(screen.getByText('لا توجد مهام معلقة حاليًا.')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'تحميل بيانات تجريبية للمعاينة' }));
    await waitFor(() => {
      expect(screen.getByText('تم تحميل ملف تجريبي للمعاينة')).toBeTruthy();
    });
    await waitFor(() => {
      expect(screen.queryByText('بداية المكتب النظيفة')).toBeNull();
    });
    expect(adapter.call).toHaveBeenCalledWith('load_demo_data', {});

    const callsBeforeRefresh = dashCalls;
    await user.click(screen.getByRole('button', { name: 'تحديث' }));
    await waitFor(() => {
      expect(dashCalls).toBeGreaterThan(callsBeforeRefresh);
    });
  });

  it('shows error notice when load_demo_data fails', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return createMockMeta();
      if (method === 'dashboard') return createEmptyDashboard();
      if (method === 'load_demo_data') throw new Error('القاعدة غير فارغة');
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => {
      expect(screen.getByText('بداية المكتب النظيفة')).toBeTruthy();
    });

    await user.click(screen.getByRole('button', { name: 'تحميل بيانات تجريبية للمعاينة' }));
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('القاعدة غير فارغة');
    });
  });

  it('shows loading and error states when dashboard fails, and retries cleanly', async () => {
    let shouldFail = true;
    let resolveDash!: (value: CeDashboardResponse) => void;
    const adapter = makeAdapter((method) => {
      if (method === 'meta') return Promise.resolve(createMockMeta());
      if (method === 'dashboard') {
        if (shouldFail) return Promise.reject(new Error('تعذّر قراءة لوحة القيادة'));
        return new Promise<CeDashboardResponse>((res) => {
          resolveDash = res;
        });
      }
      return Promise.reject(new Error(`Unexpected call: ${method}`));
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);

    await waitFor(() => {
      expect(screen.getByText('تعذّر قراءة لوحة القيادة')).toBeTruthy();
    });

    shouldFail = false;
    await user.click(screen.getByRole('button', { name: 'إعادة المحاولة' }));
    expect(resolveDash).toBeDefined();
    resolveDash(createPopulatedDashboard());
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
    });
  });

  it('navigates to editor with selected depot, reception, and settings', async () => {
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return createMockMeta();
      if (method === 'dashboard') return createEmptyDashboard();
      if (method === 'search_depots') return { rows: [], overview: { total: 0, with_missing: 0, stale: 0 } };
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
      if (method === 'library') return { parity: {}, rows: [] };
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => {
      expect(screen.getByText('بداية المكتب النظيفة')).toBeTruthy();
    });

    await user.click(screen.getByRole('button', { name: 'إعداد هوية المكتب' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'الإعدادات والتدقيق' })).toBeTruthy();
    });
    await screen.findByRole('heading', { name: 'هوية المكتب' });

    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'كل الملفات' })).toBeTruthy();
    });
    await user.click(screen.getByRole('button', { name: 'كل الملفات' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'الاستقبال والمتابعة' })).toBeTruthy();
    });
  });

  it('opens a depot from work queue and handles optional/empty fields safely', async () => {
    const sparseDashboard: CeDashboardResponse = {
      work_queue: {
        total: 1,
        counts: {},
        items: [
          {
            depot_id: 77,
            ref_no: '77',
            state: 'DEPOSIT',
            state_label: 'إيداع',
            action: 'متابعة',
            reason: '',
          },
        ],
      },
      depots: [{ id: 77 }],
    };
    const adapter = makeAdapter(async (method) => {
      if (method === 'meta') return { contract: { api_version: '1.0' }, states: [] };
      if (method === 'dashboard') return sparseDashboard;
      if (method === 'search_depots') {
        return {
          rows: [{ id: 77, ref_no: '77', party1: '', state: 'DEPOSIT', state_label: 'إيداع' }],
        };
      }
      if (method === 'depot_detail') {
        return {
          depot: { id: 77, ref_no: '77', party1: '', state: 'DEPOSIT' },
          state_label: 'إيداع',
          clauses: [],
          variables: [],
          warnings: [],
          excluded: [],
          manual_excluded: [],
          rule_hidden: [],
          readiness: {},
          transitions: [],
          working_copy: {},
          docs_completeness: {},
          modeles: [],
          signing: {},
          export_templates: [],
        };
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => {
      expect(screen.getByText('#77')).toBeTruthy();
    });
    expect(screen.getByText(/مكتب التوثيق/)).toBeTruthy();
    expect(screen.getByText('0 / 0')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'فتح' }));
    await waitFor(() => {
      expect((screen.getByLabelText('اختر ملف العقد') as HTMLSelectElement).value).toBe('77');
    });
    expect(screen.getByText('فهرس البنود')).toBeTruthy();
  });

  it('checks security_status in NewDepotDialog: redirects when locked and creates depot when unlocked', async () => {
    let locked = true;
    const adapter = makeAdapter(async (method, params) => {
      if (method === 'meta') return createMockMeta();
      if (method === 'dashboard') return createEmptyDashboard();
      if (method === 'security_status') return { locked };
      if (method === 'settings') {
        return {
          office: {},
          identity: { complete: false },
          followup_settings: { stale_days: 7, reminder_days: 3, channel: 'هاتف' },
          system: { db_bytes: 0 },
          encryption: { configured: true, unlocked: false },
          license: { status: 'unlicensed' },
          docs_policies: [],
        };
      }
      if (method === 'library') return { parity: {}, rows: [] };
      if (method === 'create_depot') {
        expect(params?.party1).toBe('يوسف منصور');
        return { depot_id: 99, view: { depot: { id: 99, ref_no: '2026-099' } } };
      }
      if (method === 'search_depots') {
        return {
          rows: [
            {
              id: 99,
              ref_no: '2026-099',
              party1: 'يوسف منصور',
              state: 'DEPOSIT',
              state_label: 'إيداع',
            },
          ],
        };
      }
      if (method === 'depot_detail') {
        return {
          depot: { id: 99, ref_no: '2026-099', party1: 'يوسف منصور', state: 'DEPOSIT' },
          state_label: 'إيداع',
          clauses: [],
          variables: [],
          warnings: [],
          excluded: [],
          manual_excluded: [],
          rule_hidden: [],
          readiness: {},
          transitions: [],
          working_copy: {},
          docs_completeness: {},
          modeles: [],
          signing: {},
          export_templates: [],
        };
      }
      throw new Error(`Unexpected call: ${method}`);
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
    });

    await user.click(screen.getByRole('button', { name: 'استقبال ملف جديد' }));
    await waitFor(() => {
      expect(screen.getByText('فتح البيانات المشفّرة سابقًا')).toBeTruthy();
    });
    await user.click(screen.getByRole('button', { name: 'إعدادات الأمان' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'الإعدادات والتدقيق' })).toBeTruthy();
    });
    await screen.findByRole('heading', { name: 'قفل الخمول والوصول المشفّر' });

    locked = false;
    await user.click(screen.getByRole('button', { name: 'لوحة القيادة' }));
    await user.click(await screen.findByRole('button', { name: 'تسجيل أول ملف' }));
    await waitFor(() => {
      expect(screen.getByText('تسجيل ملف إيداع جديد')).toBeTruthy();
    });
    await user.type(screen.getByLabelText('الطرف الأول *'), 'يوسف منصور');
    await user.click(screen.getByRole('button', { name: 'إنشاء الملف' }));

    await waitFor(() => {
      expect((screen.getByLabelText('اختر ملف العقد') as HTMLSelectElement).value).toBe('99');
    });
    expect(screen.getByText('تم إنشاء الملف #2026-099')).toBeTruthy();
  });
});
