(function (g) {
  'use strict';

  const esc = (s) =>
    String(s == null ? '' : s).replace(/[&<>"']/g, (ch) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch]
    );

  const fmtMoney = (n) => {
    const num = Number(n || 0);
    if (!Number.isFinite(num)) return '0';
    return num.toLocaleString('en-US', { maximumFractionDigits: 2 });
  };

  const fmtBytes = (b) => {
    const n = Number(b || 0);
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  };

  const shortDate = (s) => (s ? String(s).slice(0, 10) : '—');

  function toast(msg, kind) {
    const host = document.getElementById('toaster');
    if (!host) return;
    while (host.children.length >= 2) {
      host.firstElementChild.remove();
    }
    const el = document.createElement('div');
    el.className = 'toast' + (kind === 'error' ? ' error' : '');
    el.innerHTML = `${g.ic(kind === 'error' ? 'warn' : 'checkCircle', 17)}<span>${esc(msg)}</span>`;
    host.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transition = 'opacity .2s';
      setTimeout(() => el.remove(), 220);
    }, kind === 'error' ? 4200 : 2500);
  }

  function hydrateIcons(root) {
    (root || document).querySelectorAll('i[data-ic]').forEach((node) => {
      const name = node.getAttribute('data-ic');
      const size = Number(node.getAttribute('data-size') || 18);
      node.outerHTML = g.ic(name, size);
    });
  }

  function openModal({ title, icon, wide, bodyHtml, footHtml, onMount }) {
    const dlg = document.getElementById('dlg');
    const content = document.getElementById('dialogContent');
    dlg.className = wide ? 'wide' : '';
    content.innerHTML = `
      <div class="modalHead">
        <h2 id="dialogTitle">${g.ic(icon || 'doc', 20)}<span>${esc(title)}</span></h2>
        <button class="iconbtn" type="button" data-close-dlg aria-label="إغلاق">${g.ic('close', 18)}</button>
      </div>
      <div class="dialogError" id="dlgErr" hidden></div>
      <div class="modalBody">${bodyHtml}</div>
      ${footHtml ? `<div class="modalFoot">${footHtml}</div>` : ''}
    `;
    content.querySelectorAll('[data-close-dlg]').forEach((btn) => {
      btn.onclick = () => closeModal();
    });
    if (!dlg.open) dlg.showModal();
    if (typeof onMount === 'function') onMount(content, { setError: setModalError, close: closeModal });
  }

  function setModalError(msg) {
    const err = document.getElementById('dlgErr');
    if (!err) return;
    if (!msg) {
      err.hidden = true;
      err.textContent = '';
    } else {
      err.hidden = false;
      err.textContent = msg;
    }
  }

  function closeModal() {
    const dlg = document.getElementById('dlg');
    if (dlg && dlg.open) dlg.close();
  }

  async function downloadBase64(b64, filename, mime) {
    const safeName = filename || 'document.docx';
    if (g.CE && typeof g.CE.isQt === 'function' && g.CE.isQt()) {
      if (typeof g.CE.saveFile !== 'function') {
        throw new Error('آلية الحفظ الأصلي غير متاحة؛ أعد بناء نسخة سطح المكتب');
      }
      return g.CE.saveFile(safeName, mime || 'application/octet-stream', b64);
    }

    const bin = atob(String(b64 || ''));
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    const blob = new Blob([arr], { type: mime || 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = safeName;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(url);
      a.remove();
    }, 1000);
    return { ok: true, browserDownload: true, filename: safeName, bytes: arr.byteLength };
  }

  function savedFileMessage(result, label) {
    if (!result || result.canceled) return '';
    if (result.path) return `${label}: ${result.path}`;
    if (result.browserDownload) return `${label} — بدأ تنزيل الملف في المتصفح`;
    return label;
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || '');
        const idx = res.indexOf(',');
        resolve(idx >= 0 ? res.slice(idx + 1) : res);
      };
      reader.onerror = () => reject(reader.error || new Error('تعذّرت قراءة الملف'));
      reader.readAsDataURL(file);
    });
  }

  g.UI = {
    esc,
    fmtMoney,
    fmtBytes,
    shortDate,
    toast,
    hydrateIcons,
    openModal,
    setModalError,
    closeModal,
    downloadBase64,
    savedFileMessage,
    fileToBase64,
  };
})(globalThis);
