import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter } from '../api/bridge';
import { createCeApi } from '../api/ceApi';
import type { CeMetaResponse } from '../api/ceTypes';
import { App } from './App';

function makeMockAdapter(overrides?: Partial<MatnBridgeAdapter>): MatnBridgeAdapter {
  const defaultMeta: CeMetaResponse = {
    contract: { api_version: '1.0' },
    states: [
      { key: 'DRAFT', label: 'مسودة' },
      { key: 'APPROVED', label: 'معتمد' },
    ],
    license: { enforcement_paused: true, licensed: true, enforced: false },
  };

  return {
    transportKind: () => 'qwebchannel',
    isQt: () => true,
    transportLabel: () => 'وضع سطح المكتب (QWebChannel)',
    setOnUnauthorized: () => {},
    call: vi.fn(async (method: string) => {
      if (method === 'meta') return defaultMeta;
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

describe('Matn React starter AppShell', () => {
  it('loads meta over desktop adapter, displays contract info, and switches navigation without refetching meta', async () => {
    const adapter = makeMockAdapter();
    const api = createCeApi(adapter);
    const user = userEvent.setup();

    render(<App api={api} />);

    await waitFor(() => {
      expect(screen.getByText('متصل بالمحرك')).toBeTruthy();
    });
    expect(document.getElementById('workbench')?.getAttribute('data-app-ready')).toBe('true');
    expect(screen.getByText('1.0')).toBeTruthy();
    expect(screen.getByText('مجمّد مؤقتًا (نسخة تجريبية)')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'تحرير الملف' }));
    expect(screen.getByText('هيكل React التأسيسي — تحرير الملف')).toBeTruthy();
    expect(adapter.call).toHaveBeenCalledTimes(1);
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
