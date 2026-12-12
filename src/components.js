/* Presentation helpers. Dynamic values are escaped; dialog bodies are built by trusted view code. */
(function (global) {
  'use strict';
  const { esc } = global.MatnSurface;
  const $ = (s, r = document) => r.querySelector(s),
    $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const modal = $('#dlg'),
    popup = $('#popup');
  function hydrate() {
    for (const n of $$('i[data-ic]'))
      n.outerHTML = ic(n.dataset.ic, n.dataset.size ? Number(n.dataset.size) : 18);
  }
  function toast(message, warn = false) {
    const holder = modal.open ? $('.modalToast') || $('#toaster') : $('#toaster');
    const el = document.createElement('div');
    el.className = 'toast' + (warn ? ' error' : '');
    el.innerHTML = ic(warn ? 'warn' : 'checkCircle', 18) + `<span>${esc(message)}</span>`;
    holder.replaceChildren(el);
    setTimeout(() => el.remove(), warn ? 5200 : 2900);
  }
  function dialogError(text) {
    if (!modal.open) {
      toast(text, true);
      return;
    }
    const n = $('#dialogError');
    n.hidden = !text;
    n.textContent = text;
  }
  function btn(action, label, icon = '', cl = 'outline', v = '', extra = '') {
    return `<button type="button" class="btn ${cl}" data-act="${action}" data-v="${esc(v)}" ${extra}>${icon ? ic(icon, 17) : ''}<span>${esc(label)}</span></button>`;
  }
  function modalOpen({ title, icon = 'doc', body, foot = '', size = '', initial = '' }) {
    hideMenu();
    modal.className = size;
    $('#dialogContent').innerHTML =
      `<div class="modalHead"><h2 id="dialogTitle">${ic(icon, 21)}${esc(title)}</h2><button class="iconbtn" data-act="close" title="إغلاق" aria-label="إغلاق">${ic('close')}</button></div><div class="modalBody">${body}</div><div id="dialogError" role="alert" class="dialogError" hidden></div>${foot ? `<div class="modalFoot">${foot}</div>` : ''}<div class="modalToast" aria-live="polite"></div>`;
    if (!modal.open) modal.showModal();
    const target = initial ? $(initial, modal) : $('.modalHead button', modal);
    target?.focus({ preventScroll: true });
    if (target?.select) target.select();
    $('.modalBody').scrollTop = 0;
  }
  function closeDialog() {
    if (modal.open) modal.close();
    $('#dialogContent').replaceChildren();
  }
  function input(id, label, val = '', opts = {}) {
    return `<label class="formlabel">${esc(label)}<input type="${opts.type || 'text'}" maxlength="${opts.max || 130}" id="${id}" value="${esc(val)}" placeholder="${esc(opts.ph || '')}" dir="${opts.dir || 'rtl'}" autocomplete="off">${opts.note ? `<span class="small">${esc(opts.note)}</span>` : ''}</label>`;
  }
  const cancel = () => btn('close', 'إلغاء');
  const item = (action, label, icon, value = '', note = '', cls = '', disabled = false) => ({
    action,
    label,
    icon,
    value,
    note,
    cls,
    disabled,
  });
  function menu(anchor, items, wide = false) {
    const rect = anchor.getBoundingClientRect();
    popup.className = wide ? 'wide' : '';
    popup.innerHTML = items
      .map((t) =>
        t === null
          ? '<hr>'
          : typeof t === 'string'
            ? `<div class="menu-label">${esc(t)}</div>`
            : `<button role="menuitem" data-act="${t.action}" data-v="${esc(t.value)}" ${t.disabled ? 'disabled' : ''} class="${t.cls || ''}">${ic(t.icon, 17)}<span>${esc(t.label)}</span>${t.note ? `<small>${esc(t.note)}</small>` : ''}</button>`,
      )
      .join('');
    popup.style.top = '0';
    popup.style.left = '0';
    popup.hidden = false;
    const w = popup.offsetWidth,
      h = popup.offsetHeight;
    const left = Math.max(10, Math.min(innerWidth - w - 10, rect.right - w));
    let top = rect.bottom + 6;
    if (top + h > innerHeight - 12)
      top = rect.top >= h + 12 ? rect.top - h - 6 : Math.max(10, innerHeight - h - 10);
    popup.style.left = left + 'px';
    popup.style.top = top + 'px';
    popup.dataset.openBy = anchor.dataset.act || 'none';
    popup.dataset.who = anchor.dataset.v || '';
  }
  function hideMenu() {
    popup.hidden = true;
    popup.dataset.openBy = '';
    popup.dataset.who = '';
  }
  function stamp(t) {
    return new Date(t).toLocaleString('ar-DZ-u-nu-latn', {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
  }
  function saveAs(data, type, name) {
    const blob = new Blob([data], { type });
    const u = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = u;
    a.download = name;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(u), 60000);
  }
  function events(run) {
    document.addEventListener('pointerdown', (e) => {
      if (!popup.hidden && !popup.contains(e.target) && !e.target.closest('[data-act]')) hideMenu();
    });
    document.addEventListener('click', (e) => {
      const b = e.target.closest('[data-act]');
      if (!b) return;
      const same =
        popup.dataset.openBy === b.dataset.act &&
        popup.dataset.who === (b.dataset.v || '') &&
        !popup.contains(b);
      hideMenu();
      if (!same) run(b.dataset.act, b.dataset.v ?? '', b);
    });
    modal.addEventListener('cancel', (e) => {
      e.preventDefault();
      closeDialog();
    });
    document.addEventListener('keydown', (e) => {
      if (!popup.hidden) {
        if (e.key === 'Escape') {
          hideMenu();
          e.preventDefault();
          return;
        }
        if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
          const list = $$('button:enabled', popup),
            i = list.indexOf(document.activeElement);
          if (!list.length) return;
          list[(i + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length].focus();
          e.preventDefault();
        }
      }
      if (e.key === 'Escape' && !modal.open) run('closeRails');
      if (modal.open && e.key === 'Enter' && e.target.nodeName === 'INPUT' && !e.isComposing) {
        const ok = $('.modalFoot .primary', modal);
        if (ok) {
          e.preventDefault();
          ok.click();
        }
      }
    });
    window.addEventListener('resize', hideMenu);
    document.addEventListener(
      'scroll',
      (e) => {
        if (!popup.hidden && e.target !== popup) hideMenu();
      },
      true,
    );
  }
  global.MatnUI = {
    $,
    $$,
    modal,
    popup,
    hydrate,
    toast,
    dialogError,
    btn,
    modalOpen,
    closeDialog,
    input,
    cancel,
    item,
    menu,
    hideMenu,
    stamp,
    saveAs,
    events,
  };
})(globalThis);
