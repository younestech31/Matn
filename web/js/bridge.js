(function (g) {
  'use strict';

  /**
   * Dual-transport client for contract-engine's BridgeDispatcher:
   *  - Desktop (PySide6 QWebEngineView): uses QWebChannel (zero HTTP server).
   *    Prefers non-blocking invokeAsync + responseReady signal when available,
   *    with automatic fallback to invoke().
   *  - Local/LAN HTTP server (Express): uses POST /api/ce with server-issued
   *    Bearer session token held strictly in JS memory (never localStorage/sessionStorage).
   */
  let qtBridgePromise = null;
  let qtAsyncListenerAttached = false;
  let qtRequestSeq = 0;
  const qtSessionNonce = (g.crypto && typeof g.crypto.randomUUID === 'function')
    ? g.crypto.randomUUID().slice(0, 8)
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  const qtPending = new Map();
  let sessionToken = '';
  let onUnauthorizedCb = null;

  function isQt() {
    return Boolean(g.qt && g.qt.webChannelTransport && typeof g.QWebChannel === 'function');
  }

  function makeBridgeError(data, fallbackMsg) {
    const err = new Error((data && data.error) || fallbackMsg);
    if (data && data.code) err.code = data.code;
    if (data && data.kind) err.kind = data.kind;
    if (data && data.api_version) err.apiVersion = data.api_version;
    return err;
  }

  function detectQtBridge() {
    if (!isQt()) {
      return Promise.resolve(null);
    }
    if (!qtBridgePromise) {
      qtBridgePromise = new Promise((resolve) => {
        try {
          new g.QWebChannel(g.qt.webChannelTransport, (channel) => {
            const obj = channel.objects && channel.objects.ceBridge ? channel.objects.ceBridge : null;
            if (obj && !qtAsyncListenerAttached && obj.responseReady && typeof obj.responseReady.connect === 'function') {
              obj.responseReady.connect((reqId, rawJson) => {
                const entry = qtPending.get(String(reqId));
                if (!entry) return;
                qtPending.delete(String(reqId));
                entry.resolve(rawJson);
              });
              qtAsyncListenerAttached = true;
            }
            resolve(obj);
          });
        } catch (_err) {
          resolve(null);
        }
      });
    }
    return qtBridgePromise;
  }

  function setOnUnauthorized(cb) {
    onUnauthorizedCb = typeof cb === 'function' ? cb : null;
  }

  function authHeaders(extra) {
    const headers = Object.assign({ 'Content-Type': 'application/json', 'X-Matn-Request': '1' }, extra || {});
    if (sessionToken) {
      headers.Authorization = `Bearer ${sessionToken}`;
    }
    return headers;
  }

  async function authStatus() {
    if (isQt()) {
      return { ok: true, required: false, authenticated: true, needsSetup: false, desktop: true };
    }
    const headers = {};
    if (sessionToken) headers.Authorization = `Bearer ${sessionToken}`;
    const res = await fetch('/api/auth/status', { headers });
    if (!res.ok) throw new Error('تعذّر التحقق من حالة الجلسة');
    return res.json();
  }

  async function setupAuth(passcode) {
    const res = await fetch('/api/auth/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Matn-Request': '1' },
      body: JSON.stringify({ passcode }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw makeBridgeError(data, 'تعذّر حفظ كلمة المرور المحلية');
    }
    sessionToken = String(data.token || '');
    return data;
  }

  async function loginAuth(passcode) {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Matn-Request': '1' },
      body: JSON.stringify({ passcode }),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw makeBridgeError(data, 'كلمة المرور غير صحيحة');
    }
    sessionToken = String(data.token || '');
    return data;
  }

  async function logoutAuth() {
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

  async function call(method, params) {
    const reqId = `matn-${qtSessionNonce}-${++qtRequestSeq}`;
    const payload = { id: reqId, method, params: params || {} };
    const qtObj = await detectQtBridge();
    let data;
    if (qtObj && qtAsyncListenerAttached && typeof qtObj.invokeAsync === 'function') {
      const raw = await new Promise((resolve, reject) => {
        let fallbackTimer = null;
        let settled = false;
        const finish = (fn, value) => {
          if (settled) return;
          settled = true;
          if (fallbackTimer !== null) clearTimeout(fallbackTimer);
          qtPending.delete(reqId);
          fn(value);
        };
        qtPending.set(reqId, {
          resolve: (value) => finish(resolve, value),
          reject: (value) => finish(reject, value),
        });
        fallbackTimer = setTimeout(() => {
          if (settled) return;
          let elapsed = 0;
          const pollResponse = () => {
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
              return;
            }
          };
          pollResponse();
        }, 5000);
        try {
          qtObj.invokeAsync(reqId, JSON.stringify(payload));
        } catch (err) {
          finish(reject, err);
        }
      });
      data = JSON.parse(raw);
    } else if (qtObj && typeof qtObj.invoke === 'function') {
      const raw = await new Promise((resolve, reject) => {
        try {
          qtObj.invoke(JSON.stringify(payload), (value) => resolve(value));
        } catch (err) {
          reject(err);
        }
      });
      if (typeof raw !== 'string') throw new Error('QWebChannel synchronous bridge returned an invalid response');
      data = JSON.parse(raw);
    } else {
      const res = await fetch('/api/ce', {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify(payload),
      });
      let parsed = null;
      const text = await res.text();
      try {
        parsed = text ? JSON.parse(text) : null;
      } catch (_e) {
        parsed = null;
      }
      if (res.status === 401) {
        sessionToken = '';
        if (onUnauthorizedCb) onUnauthorizedCb();
        throw makeBridgeError(parsed, 'انتهت الجلسة — أدخل كلمة المرور للمتابعة');
      }
      if (!res.ok) {
        throw makeBridgeError(parsed, text || 'تعذّر الاتصال بمحرك Python');
      }
      data = parsed;
    }
    if (!data || !data.ok) {
      throw makeBridgeError(data, 'رفض المحرك تنفيذ العملية');
    }
    return data.result;
  }

  async function saveFile(filename, mime, contentB64) {
    const qtObj = await detectQtBridge();
    if (!qtObj || typeof qtObj.saveFile !== 'function') {
      throw new Error('الحفظ الأصلي غير متاح في بيئة سطح المكتب');
    }
    const raw = await new Promise((resolve, reject) => {
      try {
        qtObj.saveFile(
          String(filename || 'document'),
          String(mime || 'application/octet-stream'),
          String(contentB64 || ''),
          (value) => resolve(value),
        );
      } catch (err) {
        reject(err);
      }
    });
    let result;
    try {
      result = JSON.parse(String(raw || ''));
    } catch (_err) {
      throw new Error('استجابة الحفظ من Python غير صالحة');
    }
    if (!result || !result.ok) {
      throw makeBridgeError(result, 'تعذّر حفظ الملف على الجهاز');
    }
    return result;
  }

  function transportLabel() {
    return isQt()
      ? 'وضع سطح المكتب (QWebChannel)'
      : 'محرك Python محلي (جلسة محمية)';
  }

  g.CE = {
    call,
    saveFile,
    transportLabel,
    isQt,
    authStatus,
    setupAuth,
    loginAuth,
    logoutAuth,
    setOnUnauthorized,
  };
})(globalThis);
