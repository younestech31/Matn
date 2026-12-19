(function (g) {
  'use strict';

  /**
   * Dual-transport client for contract-engine's BridgeDispatcher:
   *  - Desktop (PySide6 QWebEngineView): uses QWebChannel (zero HTTP server).
   *  - Local/LAN HTTP server (Express): uses POST /api/ce with server-issued
   *    Bearer session token held strictly in JS memory (never localStorage/sessionStorage).
   */
  let qtBridgePromise = null;
  let sessionToken = '';
  let onUnauthorizedCb = null;

  function isQt() {
    return Boolean(g.qt && g.qt.webChannelTransport && typeof g.QWebChannel === 'function');
  }

  function detectQtBridge() {
    if (!isQt()) {
      return Promise.resolve(null);
    }
    if (!qtBridgePromise) {
      qtBridgePromise = new Promise((resolve) => {
        try {
          new g.QWebChannel(g.qt.webChannelTransport, (channel) => {
            resolve(channel.objects && channel.objects.ceBridge ? channel.objects.ceBridge : null);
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
      throw new Error((data && data.error) || 'تعذّر حفظ كلمة المرور المحلية');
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
      throw new Error((data && data.error) || 'كلمة المرور غير صحيحة');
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
    const payload = { method, params: params || {} };
    const qtObj = await detectQtBridge();
    let data;
    if (qtObj && typeof qtObj.invoke === 'function') {
      const raw = await new Promise((resolve, reject) => {
        try {
          qtObj.invoke(JSON.stringify(payload), resolve);
        } catch (err) {
          reject(err);
        }
      });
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
        throw new Error((parsed && parsed.error) || 'انتهت الجلسة — أدخل كلمة المرور للمتابعة');
      }
      if (!res.ok) {
        throw new Error((parsed && parsed.error) || text || 'تعذّر الاتصال بمحرك Python');
      }
      data = parsed;
    }
    if (!data || !data.ok) {
      throw new Error((data && data.error) || 'رفض المحرك تنفيذ العملية');
    }
    return data.result;
  }

  function transportLabel() {
    return isQt()
      ? 'وضع سطح المكتب (QWebChannel)'
      : 'محرك Python محلي (جلسة محمية)';
  }

  g.CE = {
    call,
    transportLabel,
    isQt,
    authStatus,
    setupAuth,
    loginAuth,
    logoutAuth,
    setOnUnauthorized,
  };
})(globalThis);
