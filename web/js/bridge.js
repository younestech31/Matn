(function (g) {
  'use strict';

  /**
   * Dual-transport client for contract-engine's BridgeDispatcher:
   *  - Desktop (PySide6 QWebEngineView): uses QWebChannel (zero HTTP server).
   *  - Local preview server (Express): uses POST /api/ce (JSON-RPC -> Python stdio).
   */
  let qtBridgePromise = null;

  function detectQtBridge() {
    if (!g.qt || !g.qt.webChannelTransport || typeof g.QWebChannel !== 'function') {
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
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const text = await res.text();
        throw new Error(text || 'تعذّر الاتصال بمحرك Python');
      }
      data = await res.json();
    }
    if (!data || !data.ok) {
      throw new Error((data && data.error) || 'رفض المحرك تنفيذ العملية');
    }
    return data.result;
  }

  function transportLabel() {
    return g.qt && g.qt.webChannelTransport
      ? 'وضع سطح المكتب (QWebChannel)'
      : 'محرك Python محلي';
  }

  g.CE = { call, transportLabel };
})(globalThis);
