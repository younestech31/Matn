import type {
  AuthStatusResponse,
  AuthTokenResponse,
  BridgeEnvelope,
  BridgeTransportKind,
  CeMethodName,
  CeParams,
  GeneratedFileLocation,
  PickedFileResult,
  QtBridgeObject,
  QtGlobalHost,
  SaveGeneratedFileResult,
} from './ceTypes';
import { createBridgeError } from './errors';

export interface PickOpenFileOptions {
  caption?: string;
  filter?: string;
  accept?: string;
}

export interface PickSaveFileOptions {
  suggestedName?: string;
  filter?: string;
}

export interface PreviewExportItem {
  id: string;
  kind: 'working_copy' | 'staged_download';
  rel: string;
  filename: string;
  size: number;
  mtime: string;
}

export interface ReadyPreviewDownload {
  id: string;
  filename: string;
  url: string;
  stagedRel?: string;
  autoTriggered?: boolean;
  createdAt: string;
}

export function invokeBrowserDownload(url: string, filename: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.rel = 'noopener';
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export interface MatnBridgeAdapter {
  readonly transportKind: () => BridgeTransportKind;
  readonly isQt: () => boolean;
  readonly transportLabel: () => string;
  readonly setOnUnauthorized: (cb: (() => void) | null) => void;
  readonly call: <TResult = unknown>(method: CeMethodName, params?: CeParams) => Promise<TResult>;
  readonly authStatus: () => Promise<AuthStatusResponse>;
  readonly setupAuth: (passcode: string) => Promise<AuthTokenResponse>;
  readonly loginAuth: (passcode: string) => Promise<AuthTokenResponse>;
  readonly logoutAuth: () => Promise<void>;
  readonly pickOpenFile: (opts?: PickOpenFileOptions) => Promise<PickedFileResult | null>;
  readonly pickSaveFile: (opts?: PickSaveFileOptions) => Promise<string | null>;
  readonly triggerStagedDownload: (stagedRel: string) => Promise<void>;
  readonly saveGeneratedFile: (generatedId: number) => Promise<SaveGeneratedFileResult>;
  // HTTP preview only (no-ops / empty under production Qt QWebChannel).
  readonly listPreviewExports?: () => Promise<PreviewExportItem[]>;
  readonly preparePreviewExport?: (
    kind: PreviewExportItem['kind'],
    rel: string,
  ) => Promise<{ url: string; filename: string } | null>;
  readonly subscribePreviewDownloads?: (
    listener: (item: ReadyPreviewDownload) => void,
  ) => () => void;
}

interface PendingQtRequest {
  resolve: (rawJson: string) => void;
  reject: (err: unknown) => void;
}

function makeSessionNonce(): string {
  const cryptoObj = globalThis.crypto;
  if (cryptoObj && typeof cryptoObj.randomUUID === 'function') {
    return cryptoObj.randomUUID().slice(0, 8);
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function getQtHost(): QtGlobalHost {
  return globalThis as unknown as QtGlobalHost;
}

function parseEnvelope<TResult>(rawJson: string): BridgeEnvelope<TResult> {
  const parsed = JSON.parse(rawJson) as unknown;
  if (!parsed || typeof parsed !== 'object') {
    throw createBridgeError(null, 'استجابة غير صالحة من محرك Python');
  }
  return parsed as BridgeEnvelope<TResult>;
}

/**
 * Creates a dual-transport adapter:
 *  - Desktop (PySide6 QWebEngineView): uses QWebChannel (invokeAsync + responseReady,
 *    with pollAsyncResponse recovery and synchronous invoke fallback).
 *  - Browser preview (Express HTTP): uses POST /api/ce with an in-memory Bearer token
 *    (never stored in localStorage or sessionStorage).
 */
export function createBridgeAdapter(hostOverride?: QtGlobalHost): MatnBridgeAdapter {
  const host = hostOverride ?? getQtHost();
  let qtBridgePromise: Promise<QtBridgeObject | null> | null = null;
  let qtAsyncListenerAttached = false;
  let qtRequestSeq = 0;
  const qtSessionNonce = makeSessionNonce();
  const qtPending = new Map<string, PendingQtRequest>();
  let sessionToken = '';
  let onUnauthorizedCb: (() => void) | null = null;

  function isQt(): boolean {
    return Boolean(
      host.qt
      && host.qt.webChannelTransport
      && typeof host.QWebChannel === 'function',
    );
  }

  function transportKind(): BridgeTransportKind {
    return isQt() ? 'qwebchannel' : 'http';
  }

  function transportLabel(): string {
    return isQt()
      ? 'وضع سطح المكتب (QWebChannel)'
      : 'محرك Python محلي (جلسة HTTP محمية)';
  }

  function detectQtBridge(): Promise<QtBridgeObject | null> {
    if (!isQt() || typeof host.QWebChannel !== 'function') {
      return Promise.resolve(null);
    }
    if (!qtBridgePromise) {
      qtBridgePromise = new Promise<QtBridgeObject | null>((resolve) => {
        try {
          new host.QWebChannel!(host.qt!.webChannelTransport, (channel) => {
            const obj = channel?.objects?.ceBridge ?? null;
            if (
              obj
              && !qtAsyncListenerAttached
              && obj.responseReady
              && typeof obj.responseReady.connect === 'function'
            ) {
              obj.responseReady.connect((reqId: string, rawJson: string) => {
                const key = String(reqId);
                const entry = qtPending.get(key);
                if (!entry) return;
                qtPending.delete(key);
                entry.resolve(rawJson);
              });
              qtAsyncListenerAttached = true;
            }
            resolve(obj);
          });
        } catch {
          resolve(null);
        }
      });
    }
    return qtBridgePromise;
  }

  function setOnUnauthorized(cb: (() => void) | null): void {
    onUnauthorizedCb = cb;
  }

  function authHeaders(extra?: Record<string, string>): Record<string, string> {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      'X-Matn-Request': '1',
      ...(extra ?? {}),
    };
    if (sessionToken) {
      headers.Authorization = `Bearer ${sessionToken}`;
    }
    return headers;
  }

  async function authStatus(): Promise<AuthStatusResponse> {
    if (isQt()) {
      return {
        ok: true,
        required: false,
        authenticated: true,
        needsSetup: false,
        desktop: true,
      };
    }
    const headers: Record<string, string> = {};
    if (sessionToken) {
      headers.Authorization = `Bearer ${sessionToken}`;
    }
    const res = await fetch('/api/auth/status', { headers });
    if (!res.ok) {
      throw new Error('تعذّر التحقق من حالة الجلسة');
    }
    return (await res.json()) as AuthStatusResponse;
  }

  async function setupAuth(passcode: string): Promise<AuthTokenResponse> {
    const res = await fetch('/api/auth/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Matn-Request': '1' },
      body: JSON.stringify({ passcode }),
    });
    const data = (await res.json()) as BridgeEnvelope & { token?: string };
    if (!res.ok || !data.ok) {
      throw createBridgeError(data, 'تعذّر حفظ كلمة المرور المحلية');
    }
    sessionToken = String(data.token ?? '');
    return { ok: true, token: sessionToken };
  }

  async function loginAuth(passcode: string): Promise<AuthTokenResponse> {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Matn-Request': '1' },
      body: JSON.stringify({ passcode }),
    });
    const data = (await res.json()) as BridgeEnvelope & { token?: string };
    if (!res.ok || !data.ok) {
      throw createBridgeError(data, 'كلمة المرور غير صحيحة');
    }
    sessionToken = String(data.token ?? '');
    return { ok: true, token: sessionToken };
  }

  async function logoutAuth(): Promise<void> {
    if (isQt()) return;
    try {
      await fetch('/api/auth/logout', {
        method: 'POST',
        headers: authHeaders(),
        body: '{}',
      });
    } finally {
      sessionToken = '';
    }
  }

  async function invokeViaQtAsync(
    qtObj: QtBridgeObject,
    reqId: string,
    method: CeMethodName,
    payloadJson: string,
  ): Promise<string> {
    return new Promise<string>((resolve, reject) => {
      let fallbackTimer: ReturnType<typeof setTimeout> | null = null;
      let settled = false;

      const finish = (fn: (v: never) => void, value: unknown): void => {
        if (settled) return;
        settled = true;
        if (fallbackTimer !== null) {
          clearTimeout(fallbackTimer);
        }
        qtPending.delete(reqId);
        fn(value as never);
      };

      qtPending.set(reqId, {
        resolve: (rawJson) => finish(resolve, rawJson),
        reject: (err) => finish(reject, err),
      });

      fallbackTimer = setTimeout(() => {
        if (settled) return;
        let elapsed = 0;
        const pollResponse = (): void => {
          if (settled) return;
          try {
            if (typeof qtObj.pollAsyncResponse !== 'function') {
              throw new Error('QWebChannel async response polling is unavailable');
            }
            qtObj.pollAsyncResponse(reqId, (raw) => {
              if (typeof raw === 'string' && raw) {
                finish(resolve, raw);
                return;
              }
              elapsed += 100;
              if (elapsed >= 15000) {
                finish(reject, new Error(`QWebChannel async response timed out: ${method}`));
                return;
              }
              fallbackTimer = setTimeout(pollResponse, 100);
            });
          } catch (err) {
            finish(reject, err);
          }
        };
        pollResponse();
      }, 5000);

      try {
        qtObj.invokeAsync!(reqId, payloadJson);
      } catch (err) {
        finish(reject, err);
      }
    });
  }

  async function call<TResult = unknown>(
    method: CeMethodName,
    params?: CeParams,
  ): Promise<TResult> {
    const reqId = `matn-${qtSessionNonce}-${++qtRequestSeq}`;
    const payload = { id: reqId, method, params: params ?? {} };
    const payloadJson = JSON.stringify(payload);
    const qtObj = await detectQtBridge();

    let data: BridgeEnvelope<TResult>;
    if (qtObj && qtAsyncListenerAttached && typeof qtObj.invokeAsync === 'function') {
      const raw = await invokeViaQtAsync(qtObj, reqId, method, payloadJson);
      data = parseEnvelope<TResult>(raw);
    } else if (qtObj && typeof qtObj.invoke === 'function') {
      const raw = await new Promise<string>((resolve, reject) => {
        try {
          qtObj.invoke!(payloadJson, (value) => resolve(value));
        } catch (err) {
          reject(err);
        }
      });
      if (typeof raw !== 'string') {
        throw new Error('QWebChannel synchronous bridge returned an invalid response');
      }
      data = parseEnvelope<TResult>(raw);
    } else {
      const res = await fetch('/api/ce', {
        method: 'POST',
        headers: authHeaders(),
        body: payloadJson,
      });
      const text = await res.text();
      let parsed: BridgeEnvelope<TResult> | null = null;
      try {
        parsed = text ? (JSON.parse(text) as BridgeEnvelope<TResult>) : null;
      } catch {
        parsed = null;
      }
      if (res.status === 401) {
        sessionToken = '';
        if (onUnauthorizedCb) onUnauthorizedCb();
        throw createBridgeError(parsed, 'انتهت الجلسة — أدخل كلمة المرور للمتابعة');
      }
      if (!res.ok) {
        throw createBridgeError(parsed, text || 'تعذّر الاتصال بمحرك Python');
      }
      if (!parsed) {
        throw createBridgeError(null, 'استجابة فارغة أو غير صالحة من الخادم');
      }
      data = parsed;
    }

    if (!data.ok) {
      throw createBridgeError(data, 'رفض المحرك تنفيذ العملية');
    }
    return data.result as TResult;
  }

  function pickFileViaBrowserInput(accept?: string): Promise<File | null> {
    return new Promise((resolve) => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = accept ?? '';
      input.style.display = 'none';
      document.body.appendChild(input);
      const cleanup = (): void => {
        if (input.parentNode) input.remove();
      };
      input.addEventListener('change', () => {
        const picked = input.files && input.files[0] ? input.files[0] : null;
        cleanup();
        resolve(picked);
      }, { once: true });
      input.addEventListener('cancel', () => {
        cleanup();
        resolve(null);
      }, { once: true });
      input.click();
    });
  }

  async function uploadPickedFile(file: File): Promise<PickedFileResult> {
    const res = await fetch('/api/files/upload', {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${sessionToken}`,
        'X-Matn-Request': '1',
        'X-Filename': encodeURIComponent(file.name || 'upload.bin'),
      },
      body: file,
    });
    const data = (await res.json().catch(() => null)) as
      | (BridgeEnvelope & { path?: string; filename?: string; bytes?: number })
      | null;
    if (!res.ok || !data || !data.ok || !data.path) {
      throw createBridgeError(data, 'تعذّر تسليم الملف إلى محرك Python');
    }
    return {
      source_path: data.path,
      filename: data.filename || file.name,
      bytes: data.bytes,
    };
  }

  async function pickOpenFile(opts?: PickOpenFileOptions): Promise<PickedFileResult | null> {
    const options = opts ?? {};
    const qtObj = await detectQtBridge();
    if (qtObj && typeof qtObj.pickOpenFile === 'function') {
      const selectedPath = await new Promise<string>((resolve) => {
        try {
          qtObj.pickOpenFile!(options.caption ?? '', options.filter ?? '', (p) => {
            resolve(typeof p === 'string' ? p : '');
          });
        } catch {
          resolve('');
        }
      });
      if (!selectedPath) return null;
      const parts = selectedPath.split(/[\\/]/);
      return {
        source_path: selectedPath,
        filename: parts[parts.length - 1] || selectedPath,
      };
    }
    const file = await pickFileViaBrowserInput(options.accept);
    if (!file) return null;
    return uploadPickedFile(file);
  }

  async function pickSaveFile(opts?: PickSaveFileOptions): Promise<string | null> {
    const options = opts ?? {};
    const qtObj = await detectQtBridge();
    if (qtObj && typeof qtObj.pickSaveFile === 'function') {
      const selectedPath = await new Promise<string>((resolve) => {
        try {
          qtObj.pickSaveFile!(options.suggestedName ?? '', options.filter ?? '', (p) => {
            resolve(typeof p === 'string' ? p : '');
          });
        } catch {
          resolve('');
        }
      });
      return selectedPath || null;
    }
    return '';
  }

  const previewDownloadListeners = new Set<(item: ReadyPreviewDownload) => void>();

  function subscribePreviewDownloads(listener: (item: ReadyPreviewDownload) => void): () => void {
    if (isQt()) return () => {};
    previewDownloadListeners.add(listener);
    return () => {
      previewDownloadListeners.delete(listener);
    };
  }

  async function listPreviewExports(): Promise<PreviewExportItem[]> {
    if (isQt()) return [];
    const res = await fetch('/api/files/preview-exports', {
      method: 'POST',
      headers: authHeaders(),
      body: '{}',
    });
    const data = (await res.json().catch(() => null)) as
      | (BridgeEnvelope & { items?: PreviewExportItem[] })
      | null;
    if (!res.ok || !data || !data.ok) {
      throw createBridgeError(data, 'تعذّر قراءة قائمة ملفات المعاينة');
    }
    return Array.isArray(data.items) ? data.items : [];
  }

  async function preparePreviewExport(
    kind: PreviewExportItem['kind'],
    rel: string,
  ): Promise<{ url: string; filename: string } | null> {
    if (isQt()) return null;
    const res = await fetch('/api/files/preview-exports/prepare', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ kind, rel }),
    });
    const data = (await res.json().catch(() => null)) as
      | (BridgeEnvelope & { url?: string; filename?: string })
      | null;
    if (!res.ok || !data || !data.ok || !data.url) {
      throw createBridgeError(data, 'تعذّر تجهيز رابط تنزيل الملف');
    }
    return { url: data.url, filename: data.filename || rel.split('/').pop() || 'download' };
  }

  async function triggerStagedDownload(stagedRel: string): Promise<void> {
    if (!stagedRel || isQt()) return;
    const res = await fetch('/api/files/prepare-download', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ rel: stagedRel }),
    });
    const data = (await res.json().catch(() => null)) as
      | (BridgeEnvelope & { token?: string })
      | null;
    if (!res.ok || !data || !data.ok || !data.token) {
      throw createBridgeError(data, 'تعذّر تجهيز تنزيل الملف');
    }
    const url = `/api/files/download/${encodeURIComponent(data.token)}`;
    const filename = stagedRel.split(/[\\/]/).pop() || 'document';
    // Invoke the browser's direct download immediately in HTTP preview mode
    // (same-tab anchor click, no popup/target=_blank).
    invokeBrowserDownload(url, filename);
    if (previewDownloadListeners.size > 0) {
      const ready: ReadyPreviewDownload = {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        filename,
        url,
        stagedRel,
        autoTriggered: true,
        createdAt: new Date().toISOString(),
      };
      for (const listener of previewDownloadListeners) {
        listener(ready);
      }
    }
  }

  async function saveGeneratedFile(generatedId: number): Promise<SaveGeneratedFileResult> {
    const id = Number(generatedId);
    if (isQt()) {
      const info = await call<GeneratedFileLocation>('get_generated_file_location', {
        generated_id: id,
      });
      const dest = await pickSaveFile({
        suggestedName: info?.original_name || 'document.docx',
        filter: 'مستندات (*.docx *.pdf)',
      });
      if (!dest) return { cancelled: true };
      return call<SaveGeneratedFileResult>('save_generated_file', {
        generated_id: id,
        dest_path: dest,
      });
    }
    const res = await call<SaveGeneratedFileResult>('save_generated_file', {
      generated_id: id,
    });
    if (res?.staged_rel) {
      await triggerStagedDownload(res.staged_rel);
    }
    return res;
  }

  return {
    transportKind,
    isQt,
    transportLabel,
    setOnUnauthorized,
    call,
    authStatus,
    setupAuth,
    loginAuth,
    logoutAuth,
    pickOpenFile,
    pickSaveFile,
    triggerStagedDownload,
    saveGeneratedFile,
    listPreviewExports,
    preparePreviewExport,
    subscribePreviewDownloads,
  };
}

export const bridgeAdapter: MatnBridgeAdapter = createBridgeAdapter();
