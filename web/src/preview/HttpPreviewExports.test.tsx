import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import type { MatnBridgeAdapter, PreviewExportItem, ReadyPreviewDownload } from '../api/bridge';
import { createCeApi } from '../api/ceApi';
import { AppProviders } from '../app/AppProviders';
import { HttpPreviewExports } from './HttpPreviewExports';

function makeAdapter(opts: {
  qt: boolean;
  items?: PreviewExportItem[];
  onEmitRef?: (fn: (item: ReadyPreviewDownload) => void) => void;
}): {
  adapter: MatnBridgeAdapter;
  listSpy: ReturnType<typeof vi.fn>;
  prepareSpy: ReturnType<typeof vi.fn>;
} {
  const listSpy = vi.fn(async () => opts.items ?? []);
  const prepareSpy = vi.fn(async (kind: PreviewExportItem['kind'], rel: string) => ({
    url: `/api/files/download/tok-${kind}`,
    filename: rel.split('/').pop() || 'file.docx',
  }));
  const subscribeSpy = vi.fn((listener: (item: ReadyPreviewDownload) => void) => {
    opts.onEmitRef?.(listener);
    return () => {};
  });

  const adapter: MatnBridgeAdapter = {
    transportKind: () => (opts.qt ? 'qwebchannel' : 'http'),
    isQt: () => opts.qt,
    transportLabel: () => (opts.qt ? 'QWebChannel' : 'HTTP'),
    setOnUnauthorized: () => {},
    call: vi.fn(async () => ({})) as MatnBridgeAdapter['call'],
    authStatus: vi.fn(async () => ({
      ok: true,
      required: false,
      authenticated: true,
      needsSetup: false,
      desktop: opts.qt,
    })),
    setupAuth: vi.fn(async () => ({ ok: true, token: 't' })),
    loginAuth: vi.fn(async () => ({ ok: true, token: 't' })),
    logoutAuth: vi.fn(async () => {}),
    pickOpenFile: vi.fn(async () => null),
    pickSaveFile: vi.fn(async () => null),
    triggerStagedDownload: vi.fn(async () => {}),
    saveGeneratedFile: vi.fn(async () => ({ cancelled: false })),
    listPreviewExports: listSpy,
    preparePreviewExport: prepareSpy,
    subscribePreviewDownloads: subscribeSpy,
  };
  return { adapter, listSpy, prepareSpy };
}

describe('HttpPreviewExports (strict HTTP preview vs Qt desktop separation)', () => {
  it('renders nothing and calls no preview endpoints in production Qt desktop mode', () => {
    const { adapter, listSpy, prepareSpy } = makeAdapter({ qt: true });
    const { container } = render(
      <AppProviders api={createCeApi(adapter)}>
        <HttpPreviewExports enabled />
      </AppProviders>,
    );
    expect(container.querySelector('.matn-preview-exports-wrap')).toBeNull();
    expect(screen.queryByRole('button', { name: /ملفات المعاينة/ })).toBeNull();
    expect(listSpy).not.toHaveBeenCalled();
    expect(prepareSpy).not.toHaveBeenCalled();
  });

  it('invokes direct browser download on one click and provides a fresh manual link fallback', async () => {
    let emitReady!: (item: ReadyPreviewDownload) => void;
    const { adapter, listSpy, prepareSpy } = makeAdapter({
      qt: false,
      items: [
        {
          id: 'working_copy:2026/1-2026/نسخة العمل.docx',
          kind: 'working_copy',
          rel: '2026/1-2026/نسخة العمل.docx',
          filename: 'نسخة العمل.docx',
          size: 4096,
          mtime: '2026-12-25T10:00:00.000Z',
        },
      ],
      onEmitRef: (fn) => {
        emitReady = fn;
      },
    });
    const clickedDownloads: Array<{ href: string | null; download: string | null; target: string | null }> = [];
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        clickedDownloads.push({
          href: this.getAttribute('href'),
          download: this.getAttribute('download'),
          target: this.getAttribute('target'),
        });
      });
    const user = userEvent.setup();

    try {
      render(
        <AppProviders api={createCeApi(adapter)}>
          <HttpPreviewExports enabled />
        </AppProviders>,
      );

      const trigger = screen.getByRole('button', { name: /ملفات المعاينة \(HTTP\)/ });
      await user.click(trigger);

      const panel = await screen.findByRole('region', {
        name: 'ملفات المعاينة المُصدَّرة — وضع HTTP فقط',
      });
      expect(within(panel).getByText('وضع المعاينة HTTP فقط')).toBeTruthy();
      expect(listSpy).toHaveBeenCalledTimes(1);

      await waitFor(() => {
        expect(within(panel).getByText('نسخة العمل.docx')).toBeTruthy();
      });

      // One-click direct download triggers <a href download> without target=_blank
      await user.click(within(panel).getByRole('button', { name: 'تنزيل' }));
      expect(prepareSpy).toHaveBeenCalledWith('working_copy', '2026/1-2026/نسخة العمل.docx');
      await waitFor(() => {
        expect(clickedDownloads).toEqual([
          {
            href: '/api/files/download/tok-working_copy',
            download: 'نسخة العمل.docx',
            target: null,
          },
        ]);
      });
      expect(within(panel).getByRole('status').textContent).toContain('تم بدء تنزيل نسخة العمل.docx');

      // Manual link fallback mints a fresh link with copy button and URL input
      await user.click(within(panel).getByRole('button', { name: 'رابط يدوي' }));
      expect(prepareSpy).toHaveBeenCalledTimes(2);
      const link = await within(panel).findByRole('link', { name: 'فتح الرابط' });
      expect(link.getAttribute('href')).toBe('/api/files/download/tok-working_copy');
      expect(link.getAttribute('target')).toBe('_blank');
      expect(link.getAttribute('rel')).toContain('noopener');
      expect(within(panel).getByRole('button', { name: 'نسخ الرابط' })).toBeTruthy();
      expect(within(panel).getByLabelText('رابط تنزيل نسخة العمل.docx')).toBeTruthy();

      // Emit an auto-triggered staged download and verify re-download normalizes leading downloads/
      act(() => {
        emitReady({
          id: 'ready-1',
          filename: 'acte-10.docx',
          url: '/api/files/download/one-time-tok',
          stagedRel: 'downloads/abc/acte-10.docx',
          autoTriggered: true,
          createdAt: '2026-12-25T10:05:00.000Z',
        });
      });

      expect(within(panel).getByText('acte-10.docx')).toBeTruthy();
      await user.click(within(panel).getByRole('button', { name: 'تنزيل مرة أخرى' }));
      expect(prepareSpy).toHaveBeenLastCalledWith('staged_download', 'abc/acte-10.docx');
    } finally {
      anchorClickSpy.mockRestore();
    }
  });
});
