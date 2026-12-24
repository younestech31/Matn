import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../api/bridge';
import { createCeApi } from '../api/ceApi';
import type { CeDashboardResponse, CeMetaResponse } from '../api/ceTypes';
import { App } from './App';

function makeMockAdapter(overrides?: Partial<MatnBridgeAdapter>): MatnBridgeAdapter {
  const defaultMeta: CeMetaResponse = {
    contract: { api_version: '1.0' },
    states: [
      { key: 'DRAFT', label: 'مسودة' },
      { key: 'APPROVED', label: 'معتمد' },
    ],
    act_types: ['بيع عقار'],
    modeles: [{ id: 1 }],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };
  const defaultDashboard: CeDashboardResponse = {
    identity: { name_ar: 'مكتب التوثيق', wilaya: 'الجزائر' },
    work_queue: { total: 0, counts: {}, items: [] },
    approval_queue: { count: 0, ready: 0, rows: [] },
    drafts_ready: [],
    reception: { total: 0, with_missing: 0, stale: 0 },
    modeles_count: 1,
    parity: { observed_rows: 26, official_files: 17, installed: 17, all_identical: true },
    audit: { ok: true },
    numbering: { ok: true },
    compliance: { window_days: 30, at_risk: [], items: [] },
    depots: [],
  };

  return {
    transportKind: () => 'qwebchannel',
    isQt: () => true,
    transportLabel: () => 'وضع سطح المكتب (QWebChannel)',
    setOnUnauthorized: () => {},
    call: vi.fn(async (method: string) => {
      if (method === 'meta') return defaultMeta;
      if (method === 'dashboard') return defaultDashboard;
      if (method === 'search_depots') return { rows: [] };
      throw new Error(`Unexpected method: ${method}`);
    }) as MatnBridgeAdapter['call'],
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
    ...overrides,
  };
}

describe('Matn React AppShell (Phase 4)', () => {
  it('loads meta + Dashboard over desktop adapter and switches to migrated Editor without refetching meta', async () => {
    const adapter = makeMockAdapter();
    const api = createCeApi(adapter);
    const user = userEvent.setup();

    render(<App api={api} />);

    await waitFor(() => {
      expect(screen.getByText('متصل بالمحرك')).toBeTruthy();
    });
    expect(document.getElementById('workbench')?.getAttribute('data-app-ready')).toBe('true');
    expect(screen.getByText(/عقد API 1\.0/)).toBeTruthy();
    expect(screen.getByText('مجمّد مؤقتًا (نسخة تجريبية)')).toBeTruthy();

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لوحة القيادة' })).toBeTruthy();
    });

    await user.click(screen.getByRole('button', { name: 'تحرير الملف' }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'لا توجد ملفات عقود بعد' })).toBeTruthy();
    });
    const metaCalls = (adapter.call as ReturnType<typeof vi.fn>).mock.calls.filter(
      (args) => args[0] === 'meta',
    );
    expect(metaCalls).toHaveLength(1);
  });

  it('shows setup passcode form in HTTP mode and unlocks after setup', async () => {
    let authed = false;
    const adapter = makeMockAdapter({
      transportKind: () => 'http',
      isQt: () => false,
      transportLabel: () => 'محرك Python محلي (جلسة HTTP محمية)',
      authStatus: vi.fn(async () => ({
        ok: true,
        required: true,
        authenticated: authed,
        needsSetup: !authed,
      })),
      setupAuth: vi.fn(async () => {
        authed = true;
        return { ok: true, token: 'tok-1' };
      }),
    });
    const user = userEvent.setup();

    render(<App api={createCeApi(adapter)} />);

    await waitFor(() => {
      expect(screen.getByText('إعداد كلمة المرور المحلية')).toBeTruthy();
    });
    await user.type(screen.getByLabelText('كلمة المرور'), 'office-pass-2026');
    await user.click(screen.getByRole('button', { name: 'حفظ والدخول' }));

    await waitFor(() => {
      expect(screen.getByText('متصل بالمحرك')).toBeTruthy();
    });
    expect(adapter.setupAuth).toHaveBeenCalledWith('office-pass-2026');
  });

  it('displays engine error cleanly when meta fails', async () => {
    const adapter = makeMockAdapter({
      call: vi.fn(async () => {
        throw new Error('انقطع الاتصال بالمحرك');
      }) as MatnBridgeAdapter['call'],
    });

    render(<App api={createCeApi(adapter)} />);

    await waitFor(() => {
      expect(screen.getByText('انقطع الاتصال بالمحرك')).toBeTruthy();
    });
    expect(document.getElementById('workbench')?.getAttribute('data-app-ready')).toBe('false');
  });
});
