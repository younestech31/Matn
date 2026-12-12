/* Matn’s editable projection. Only plain text, bold marks and opaque field nodes
   are serialized back into a section. A rendered value is never parsed as markup. */
(function (global) {
  'use strict';
  const C = global.MatnCore;
  const esc = (value) =>
    String(value ?? '').replace(
      /[&<>"']/g,
      (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[x],
    );
  const ornament =
    '<div class="ornament" aria-hidden="true"><svg width="23" height="15" viewBox="0 0 24 15" fill="none"><path d="m4 7.5 8-6 8 6-8 6z" stroke="#b79055"/><path d="m8 7.5 4-3 4 3-4 3z" fill="#b79055"/><circle cx="1.5" cy="7.5" r="1.3" fill="#b79055"/><circle cx="22.5" cy="7.5" r="1.3" fill="#b79055"/></svg></div>';
  function tokenClass(f) {
    const v = f ? C.valueCheck(f) : { error: true };
    return 'chip' + (v.empty ? ' blank' : v.error ? ' invalid' : '');
  }
  function token(f, key, value) {
    const label = esc(f?.label || key);
    return `<span class="${tokenClass(f)}" data-token="${esc(key)}" contenteditable="false" role="button" tabindex="0" title="تعديل حقل: ${label}" aria-label="تعديل حقل ${label}">${esc(value)}</span>`;
  }
  function runHtml(run, editable, dict) {
    const s = editable && run.key ? token(dict.get(run.key), run.key, run.text) : esc(run.text);
    return run.bold ? `<strong>${s}</strong>` : s;
  }
  function paperHTML(view, { editing = false, rev = 0, fields = [], active = '' } = {}) {
    const dict = new Map(fields.map((f) => [f.id, f]));
    const top = editing
      ? `<div class="paper-head"><span class="docmark">${view.sample ? 'نموذج تجريبي' : 'مسودة للمراجعة'}</span><button class="ref" title="تعديل مرجع المستند" data-act="meta">${esc(view.ref) || 'بدون مرجع'}</button></div>`
      : `<div class="paper-head finalmark">${esc(view.notice)}   •   ${esc(view.ref)}   •   مراجعة ${rev}</div>`;
    const sections = view.sections
      .map((s, i) => {
        const props = editing ? 'contenteditable="true" spellcheck="false" role="textbox"' : '';
        const heading = editing
          ? `<span class="prefix">${C.prefix(i)}</span><span class="punct">·</span><span class="hText" ${props} data-ph="عنوان البند" aria-label="عنوان البند ${i + 1}">${esc(s.title)}</span>`
          : esc(s.head);
        return `<section class="clause${active === s.id ? ' active' : ''}" data-sid="${esc(s.id)}"><h2 class="heading">${heading}</h2><div class="bodyText" ${props} data-ph="اكتب نص البند هنا…" aria-label="نص البند ${i + 1}" style="text-align:${s.align}">${s.runs.map((v) => runHtml(v, editing, dict)).join('')}</div></section>`;
      })
      .join('');
    return `${top}<h1 class="paperTitle" ${editing ? 'data-act="meta" title="تعديل العنوان"' : ''}>${esc(view.title) || 'بلا عنوان'}</h1>${ornament}${sections}<div class="tail">${esc(view.notice)}</div>`;
  }
  // Serialize only the allow-listed representation, not innerHTML. Collapse adjacent
  // equally formatted runs so a round trip does not generate stray '**' tokens.
  function extract(root) {
    const chunks = [];
    const push = (s, b) => {
      if (!s) return;
      let last = chunks.at(-1);
      if (last && last.bold === b) last.text += s;
      else chunks.push({ text: s, bold: b });
    };
    function walk(n, bold = false) {
      if (n.nodeType === Node.TEXT_NODE) {
        push(n.nodeValue, bold);
        return;
      }
      if (n.nodeType !== Node.ELEMENT_NODE) return;
      if (n.hasAttribute('data-token')) {
        push('{{' + n.dataset.token + '}}', bold);
        return;
      }
      if (n.nodeName === 'BR') {
        if (!n.hasAttribute('data-tail') && (n !== root.lastChild || n.previousSibling)) push('\n', bold);
        return;
      }
      let b =
        bold ||
        n.nodeName === 'B' ||
        n.nodeName === 'STRONG' ||
        ['bold', '700'].includes(n.style.fontWeight);
      if (n.style.fontWeight === 'normal') b = false;
      if ((n.nodeName === 'DIV' || n.nodeName === 'P') && n !== root && n.previousSibling) push('\n', b);
      for (let c of n.childNodes) walk(c, b);
    }
    walk(root);
    return chunks.map((r) => (r.bold ? '**' + r.text + '**' : r.text)).join('');
  }
  function create({ root, active, change, pick, alert, select }) {
    let last = null;
    const section = (sid) => [...root.querySelectorAll('.clause')].find((n) => n.dataset.sid === sid);
    function render(doc) {
      last = null;
      root.classList.add('editPaper');
      root.innerHTML = paperHTML(C.render(doc), { editing: true, fields: doc.fields, active: active() });
    }
    function update(f) {
      const v = C.valueCheck(f),
        text = !v.empty ? C.format(f) : f.required ? '[' + f.label + ']' : '—';
      for (const el of root.querySelectorAll('[data-token]')) {
        if (el.dataset.token !== f.id) continue;
        const isCurrent = el.classList.contains('marked');
        el.className = tokenClass(f);
        el.classList.toggle('marked', isCurrent);
        el.textContent = text;
      }
    }
    function highlight(key) {
      for (const n of root.querySelectorAll('[data-token]'))
        n.classList.toggle('marked', key === n.dataset.token);
    }
    function capture() {
      const s = document.getSelection();
      if (!s?.rangeCount) return;
      const r = s.getRangeAt(0),
        n = r.commonAncestorContainer;
      const body = (n.nodeType === 1 ? n : n.parentElement)?.closest('.bodyText');
      if (!body || !root.contains(body)) return;
      if (body.closest('.clause')?.dataset.sid === active()) last = { range: r.cloneRange(), body };
    }
    document.addEventListener('selectionchange', capture);
    function emit(node) {
      const which = node.closest('.hText,.bodyText');
      if (!which || !root.contains(which)) return;
      const sid = which.closest('[data-sid]').dataset.sid,
        isTitle = which.classList.contains('hText');
      change(
        sid,
        isTitle ? 'title' : 'text',
        isTitle ? which.textContent.replace(/[\r\n\t]/g, ' ') : extract(which),
      );
      capture();
    }
    function focusSection(id, isTitle = false) {
      const n = section(id)?.querySelector(isTitle ? '.hText' : '.bodyText');
      if (!n) return;
      n.focus({ preventScroll: true });
      const r = document.createRange();
      r.selectNodeContents(n);
      if (!isTitle) r.collapse(false);
      const s = document.getSelection();
      s.removeAllRanges();
      s.addRange(r);
      capture();
    }
    function setRange(r, node) {
      r.deleteContents();
      r.insertNode(node);
      r.setStartAfter(node);
      r.collapse(true);
      const s = document.getSelection();
      s.removeAllRanges();
      s.addRange(r);
    }
    function insertText(node, text) {
      const s = document.getSelection();
      if (!s?.rangeCount) return;
      const r = s.getRangeAt(0);
      if (!node.contains(r.commonAncestorContainer)) return;
      const fragment = document.createTextNode(text);
      setRange(r, fragment);
      // A trailing LF in a pre-wrap editable has no following line box in Chromium.
      // Keep a non-serialized layout break so the caret stays after that LF.
      if (text.endsWith('\n')) {
        const after = r.cloneRange();
        after.setEnd(node, node.childNodes.length);
        if (!after.toString().length && !node.querySelector('br[data-tail]')) {
          const br = document.createElement('br');
          br.dataset.tail = '';
          node.appendChild(br);
        }
        const s = document.getSelection();
        const cursor = document.createRange();
        cursor.setStart(fragment, fragment.length);
        cursor.collapse(true);
        s.removeAllRanges();
        s.addRange(cursor);
      }
      emit(node);
    }
    function insert(f) {
      const sid = active(),
        body = section(sid)?.querySelector('.bodyText');
      if (!body) throw new Error('اختر بندًا أولًا');
      const el = document.createElement('span');
      el.dataset.token = f.id;
      el.contentEditable = 'false';
      el.className = 'chip';
      el.textContent = f.label;
      if (last && last.body === body && body.contains(last.range.commonAncestorContainer)) {
        setRange(last.range, el);
      } else {
        if (C.norm(body.textContent) && !/[\s]$/.test(body.textContent))
          body.appendChild(document.createTextNode(' '));
        body.appendChild(el);
      }
      const text = extract(body);
      last = null;
      return { sid, text };
    }
    function bold() {
      capture();
      const t = last;
      if (
        !t ||
        !root.contains(t.body) ||
        t.body.closest('.clause').dataset.sid !== active() ||
        t.range.collapsed
      ) {
        alert('حدّد عبارة من نصّ بند واحد ثم اضغط عريض.');
        return;
      }
      t.body.focus({ preventScroll: true });
      const s = document.getSelection();
      s.removeAllRanges();
      s.addRange(t.range);
      if (!document.execCommand('bold', false, null))
        alert('تعذّر التنسيق. استخدم **النص** في نافذة المصدر.');
      else emit(t.body);
    }
    root.addEventListener('focusin', (e) => {
      const id = e.target.closest('.clause')?.dataset.sid;
      if (id) select(id);
    });
    root.addEventListener('click', (e) => {
      const field = e.target.closest('[data-token]'),
        id = e.target.closest('.clause')?.dataset.sid;
      if (id) select(id);
      if (field) {
        e.preventDefault();
        pick(field.dataset.token);
      }
    });
    root.addEventListener('input', (e) => {
      const n = e.target.closest('.bodyText');
      if (n && !n.textContent.endsWith('\n'))
        n.querySelectorAll('br[data-tail]').forEach((el) => el.remove());
      emit(e.target);
    });
    root.addEventListener('beforeinput', (e) => {
      const n = e.target.closest('.hText,.bodyText');
      if (!n) return;
      if (e.inputType === 'insertParagraph' || e.inputType === 'insertLineBreak') {
        e.preventDefault();
        if (n.classList.contains('hText')) focusSection(n.closest('.clause').dataset.sid);
        else insertText(n, '\n');
      } else if (e.inputType === 'insertFromDrop' || e.inputType === 'deleteByDrag') e.preventDefault();
    });
    root.addEventListener('keydown', (e) => {
      if (e.target.closest('[data-token]') && ['Enter', ' '].includes(e.key)) {
        e.preventDefault();
        pick(e.target.closest('[data-token]').dataset.token);
      }
    });
    root.addEventListener('paste', (e) => {
      const node = e.target.closest('.bodyText,.hText');
      if (!node) return;
      e.preventDefault();
      let text = e.clipboardData?.getData('text/plain')?.replace(/\r\n?/g, '\n');
      if (!text) return;
      if (text.length > 30000) {
        alert('تجاوز النصّ حدّ البند الواحد: 30 ألف محرف.');
        return;
      }
      if (node.classList.contains('hText')) text = text.replace(/[\s\n]+/g, ' ');
      insertText(node, text);
    });
    root.addEventListener('drop', (e) => e.preventDefault());
    root.addEventListener('contextmenu', capture);
    return {
      section,
      render,
      update,
      highlight,
      focusSection,
      insert,
      capture,
      bold,
      reset: () => {
        last = null;
      },
    };
  }
  global.MatnSurface = { create, paperHTML, esc };
})(globalThis);
