import { describe, expect, it, vi } from 'vitest';
import { createBridgeAdapter } from './bridge';
import { createCeApi } from './ceApi';
import type { QtGlobalHost } from './ceTypes';

describe('Matn dual-transport bridge adapter', () => {
  it('invokes QWebChannel invokeAsync and resolves via responseReady signal', async () => {
    let listener: ((reqId: string, raw: string) => void) | null = null;
    const host: QtGlobalHost = {
      qt: { webChannelTransport: {} },
      QWebChannel: class {
        constructor(_t: unknown, ready: (ch: { objects: { ceBridge: Record<string, unknown> } }) => void) {
          ready({
            objects: {
              ceBridge: {
                responseReady: {
                  connect(fn: (reqId: string, raw: string) => void) {
                    listener = fn;
                  },
                },
                invokeAsync(reqId: string) {
                  queueMicrotask(() => {
                    listener?.(
                      reqId,
                      JSON.stringify({
                        ok: true,
                        api_version: '1.0',
                        result: { contract: { api_version: '1.0' } },
                      }),
                    );
                  });
                },
              },
            },
          });
        }
      },
    };

    const adapter = createBridgeAdapter(host);
    expect(adapter.isQt()).toBe(true);
    expect(adapter.transportKind()).toBe('qwebchannel');

    const meta = await adapter.call<{ contract: { api_version: string } }>('meta', {});
    expect(meta.contract.api_version).toBe('1.0');
  });

  it('recovers async QWebChannel responses via pollAsyncResponse fallback', async () => {
    vi.useFakeTimers();
    try {
      const host: QtGlobalHost = {
        qt: { webChannelTransport: {} },
        QWebChannel: class {
          constructor(_t: unknown, ready: (ch: { objects: { ceBridge: Record<string, unknown> } }) => void) {
            ready({
              objects: {
                ceBridge: {
                  responseReady: { connect() {} },
                  invokeAsync() {},
                  pollAsyncResponse(_reqId: string, cb: (raw: string) => void) {
                    cb(JSON.stringify({ ok: true, api_version: '1.0', result: { text: 'مئة' } }));
                  },
                },
              },
            });
          }
        },
      };

      const adapter = createBridgeAdapter(host);
      const promise = adapter.call<{ text: string }>('tafqeet', { kind: 'number', value: '100' });
      await vi.advanceTimersByTimeAsync(5000);
      const result = await promise;
      expect(result.text).toBe('مئة');
    } finally {
      vi.useRealTimers();
    }
  });

  it('falls back to synchronous invoke and keeps unique session request IDs', async () => {
    const seenIds: string[] = [];
    const makeHost = (): QtGlobalHost => ({
      qt: { webChannelTransport: {} },
      QWebChannel: class {
        constructor(_t: unknown, ready: (ch: { objects: { ceBridge: Record<string, unknown> } }) => void) {
          ready({
            objects: {
              ceBridge: {
                invoke(rawPayload: string, cb: (raw: string) => void) {
                  const parsed = JSON.parse(rawPayload) as { id: string };
                  seenIds.push(parsed.id);
                  cb(JSON.stringify({ ok: true, api_version: '1.0', result: { id: parsed.id } }));
                },
              },
            },
          });
        }
      },
    });

    await createBridgeAdapter(makeHost()).call('meta', {});
    await createBridgeAdapter(makeHost()).call('meta', {});
    expect(seenIds).toHaveLength(2);
    expect(seenIds[0]).not.toBe(seenIds[1]);
  });

  it('defaults backup_external to false and forwards true only after explicit confirmation', async () => {
    const calls: Array<{ method: string; params: Record<string, unknown> }> = [];
    const host: QtGlobalHost = {
      qt: { webChannelTransport: {} },
      QWebChannel: class {
        constructor(_t: unknown, ready: (ch: { objects: { ceBridge: Record<string, unknown> } }) => void) {
          ready({
            objects: {
              ceBridge: {
                invoke(rawPayload: string, cb: (raw: string) => void) {
                  const parsed = JSON.parse(rawPayload) as { method: string; params: Record<string, unknown> };
                  calls.push({ method: parsed.method, params: parsed.params });
                  cb(JSON.stringify({ ok: true, api_version: '1.0', result: { ok: true } }));
                },
              },
            },
          });
        }
      },
    };

    const api = createCeApi(createBridgeAdapter(host));
    await api.downloadWorkingCopy(7);
    await api.downloadWorkingCopy(7, { backupExternal: false });
    await api.downloadWorkingCopy(7, { backupExternal: true });
    expect(calls).toEqual([
      { method: 'download_working_copy', params: { depot_id: 7, backup_external: false } },
      { method: 'download_working_copy', params: { depot_id: 7, backup_external: false } },
      { method: 'download_working_copy', params: { depot_id: 7, backup_external: true } },
    ]);
  });

  it('keeps HTTP Bearer token strictly in memory and triggers onUnauthorized on 401', async () => {
    const originalFetch = globalThis.fetch;
    const onUnauth = vi.fn();
    let seenAuthHeader = '';

    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const headers = new Headers(init?.headers);
      if (url === '/api/auth/login') {
        return new Response(JSON.stringify({ ok: true, token: 'mem-token-123' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url === '/api/ce') {
        seenAuthHeader = headers.get('Authorization') || '';
        return new Response(JSON.stringify({ ok: false, error: 'expired' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      throw new Error(`Unexpected fetch: ${url}`);
    }) as typeof fetch;

    try {
      const adapter = createBridgeAdapter({});
      adapter.setOnUnauthorized(onUnauth);
      await adapter.loginAuth('office-pass-2026');
      expect(window.localStorage.length).toBe(0);
      expect(window.sessionStorage.length).toBe(0);

      await expect(adapter.call('meta', {})).rejects.toThrow('expired');
      expect(seenAuthHeader).toBe('Bearer mem-token-123');
      expect(onUnauth).toHaveBeenCalledTimes(1);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
