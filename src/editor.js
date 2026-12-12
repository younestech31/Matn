/* Matn’s editable projection backed by MatnTree. Plain text, bold marks and opaque
   atomic field nodes are serialized through tree transactions (no execCommand). */
(function (global) {
  'use strict';
  const C = global.MatnCore;
  const Tree = global.MatnTree;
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
  function tokenAria(label, value) {
    return `حقل ${label}: ${value}، اضغط للتعديل`;
  }
  function token(f, key, value) {
    const label = esc(f?.label || key);
    const val = esc(value);
    return `<span class="${tokenClass(f)}" data-token="${esc(key)}" contenteditable="false" role="button" tabindex="0" title="تعديل حقل: ${label}" aria-label="${esc(tokenAria(f?.label || key, value))}">${val}</span>`;
  }
  function runHtml(run, editable, dict) {
    let s;
    if (editable && run.key) s = token(dict.get(run.key), run.key, run.text);
    else if (editable && run.refTarget) {
      s = `<span class="chip refchip" data-ref="${esc(run.refTarget)}" contenteditable="false" role="button" tabindex="0" title="إحالة ديناميكية: اضغط للانتقال إلى البند" aria-label="إحالة ديناميكية إلى ${esc(run.text)}، اضغط للانتقال">${esc(run.text)}</span>`;
    } else s = esc(run.text);
    return run.bold ? `<strong>${s}</strong>` : s;
  }
  function paperHTML(view, { editing = false, rev = 0, fields = [], active = '' } = {}) {
    const dict = new Map(fields.map((f) => [f.id, f]));
    const top = editing
      ? `<div class="paper-head"><span class="docmark">${view.sample ? 'نموذج تجريبي' : 'مسودة للمراجعة'}</span><button class="ref" title="تعديل مرجع المستند" data-act="meta">${esc(view.ref) || 'بدون مرجع'}</button></div>`
      : `<div class="paper-head finalmark">${esc(view.notice)}   •   ${esc(view.ref)}   •   مراجعة ${rev}</div>`;
    const sections = view.sections
      .map((s, i) => {
        const headingProps = editing
          ? 'contenteditable="true" spellcheck="false" role="textbox" aria-multiline="false"'
          : '';
        const bodyProps = editing
          ? 'contenteditable="true" spellcheck="false" role="textbox" aria-multiline="true"'
          : '';
        const heading = editing
          ? `<span class="prefix">${C.prefix(i)}</span><span class="punct">·</span><span class="hText" ${headingProps} data-ph="عنوان البند" aria-label="عنوان البند ${i + 1}">${esc(s.title)}</span>`
          : esc(s.head);
        return `<section class="clause${active === s.id ? ' active' : ''}" data-sid="${esc(s.id)}"><h2 class="heading">${heading}</h2><div class="bodyText" ${bodyProps} data-ph="اكتب نص البند هنا…" aria-label="نص البند ${i + 1}" style="text-align:${s.align}">${s.runs.map((v) => runHtml(v, editing, dict)).join('')}</div></section>`;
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
      if (n.hasAttribute('data-ref')) {
        push('{{ref.' + n.dataset.ref + '}}', bold);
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
  function domPointToOffset(bodyEl, container, offset) {
    let pos = 0;
    let found = null;
    function nodeLen(n) {
      if (n.nodeType === Node.TEXT_NODE) return n.nodeValue.length;
      if (n.nodeType !== Node.ELEMENT_NODE) return 0;
      if (n.hasAttribute('data-token') || n.hasAttribute('data-ref')) return 1;
      if (n.nodeName === 'BR') {
        return !n.hasAttribute('data-tail') && (n !== bodyEl.lastChild || n.previousSibling) ? 1 : 0;
      }
      let total = (n.nodeName === 'DIV' || n.nodeName === 'P') && n !== bodyEl && n.previousSibling ? 1 : 0;
      for (const c of n.childNodes) total += nodeLen(c);
      return total;
    }
    function walk(n) {
      if (found !== null) return;
      if (n.nodeType === Node.ELEMENT_NODE && (n.hasAttribute('data-token') || n.hasAttribute('data-ref'))) {
        if (n === container || n.contains(container)) {
          found = pos + (offset > 0 ? 1 : 0);
          return;
        }
        pos += 1;
        return;
      }
      if (n === container) {
        if (n.nodeType === Node.TEXT_NODE) {
          found = pos + Math.min(offset, n.nodeValue.length);
        } else {
          let p = pos;
          const limit = Math.min(offset, n.childNodes.length);
          for (let i = 0; i < limit; i++) p += nodeLen(n.childNodes[i]);
          found = p;
        }
        return;
      }
      if (n.nodeType === Node.TEXT_NODE) {
        pos += n.nodeValue.length;
        return;
      }
      if (n.nodeType !== Node.ELEMENT_NODE) return;
      if (n.nodeName === 'BR') {
        if (!n.hasAttribute('data-tail') && (n !== bodyEl.lastChild || n.previousSibling)) pos += 1;
        return;
      }
      if ((n.nodeName === 'DIV' || n.nodeName === 'P') && n !== bodyEl && n.previousSibling) pos += 1;
      for (const c of n.childNodes) {
        walk(c);
        if (found !== null) return;
      }
    }
    walk(bodyEl);
    return found === null ? pos : found;
  }
  function offsetToDomPoint(bodyEl, target) {
    let pos = 0;
    let found = null;
    const indexOf = (el) => Array.prototype.indexOf.call(el.parentNode.childNodes, el);
    function walk(n) {
      if (found) return;
      if (n.nodeType === Node.ELEMENT_NODE && (n.hasAttribute('data-token') || n.hasAttribute('data-ref'))) {
        if (target <= pos) {
          found = { node: n.parentNode, offset: indexOf(n) };
          return;
        }
        if (target === pos + 1) {
          found = { node: n.parentNode, offset: indexOf(n) + 1 };
          return;
        }
        pos += 1;
        return;
      }
      if (n.nodeType === Node.TEXT_NODE) {
        const len = n.nodeValue.length;
        if (target <= pos + len) {
          found = { node: n, offset: Math.max(0, target - pos) };
          return;
        }
        pos += len;
        return;
      }
      if (n.nodeType !== Node.ELEMENT_NODE) return;
      if (n.nodeName === 'BR') {
        if (!n.hasAttribute('data-tail') && (n !== bodyEl.lastChild || n.previousSibling)) {
          if (target <= pos) {
            found = { node: n.parentNode, offset: indexOf(n) };
            return;
          }
          pos += 1;
        }
        return;
      }
      if ((n.nodeName === 'DIV' || n.nodeName === 'P') && n !== bodyEl && n.previousSibling) pos += 1;
      for (const c of n.childNodes) {
        walk(c);
        if (found) return;
      }
    }
    walk(bodyEl);
    if (found) return found;
    const tail = bodyEl.querySelector('br[data-tail]');
    if (tail && tail.parentNode === bodyEl) return { node: bodyEl, offset: indexOf(tail) };
    return { node: bodyEl, offset: bodyEl.childNodes.length };
  }
  function textPointToOffset(el, container, offset) {
    let pos = 0;
    let found = null;
    function walk(n) {
      if (found !== null) return;
      if (n === container) {
        if (n.nodeType === Node.TEXT_NODE) found = pos + Math.min(offset, n.nodeValue.length);
        else {
          let p = pos;
          for (let i = 0; i < Math.min(offset, n.childNodes.length); i++)
            p += n.childNodes[i].textContent.length;
          found = p;
        }
        return;
      }
      if (n.nodeType === Node.TEXT_NODE) pos += n.nodeValue.length;
      else for (const c of n.childNodes) walk(c);
    }
    walk(el);
    return found === null ? pos : found;
  }
  function offsetToTextPoint(el, target) {
    let pos = 0;
    let found = null;
    function walk(n) {
      if (found) return;
      if (n.nodeType === Node.TEXT_NODE) {
        const len = n.nodeValue.length;
        if (target <= pos + len) {
          found = { node: n, offset: Math.max(0, target - pos) };
          return;
        }
        pos += len;
      } else for (const c of n.childNodes) walk(c);
    }
    walk(el);
    return found || { node: el, offset: el.childNodes.length };
  }
  function create({ root, active, change, pick, pickRef, alert, select, undo, fields, sections }) {
    let last = null;
    let cachedFields = [];
    let cachedSections = [];
    let composing = false;
    const dictMap = () => {
      const list = typeof fields === 'function' ? fields() : cachedFields;
      return new Map((list || []).map((f) => [f.id, f]));
    };
    const sectionList = () => (typeof sections === 'function' ? sections() : cachedSections) || [];
    const section = (sid) => [...root.querySelectorAll('.clause')].find((n) => n.dataset.sid === sid);
    function render(doc) {
      last = null;
      cachedFields = doc.fields || [];
      cachedSections = doc.sections || [];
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
        el.setAttribute('aria-label', tokenAria(f.label, text));
      }
    }
    function highlight(key) {
      for (const n of root.querySelectorAll('[data-token]'))
        n.classList.toggle('marked', key === n.dataset.token);
    }
    function bodyTreeRange(body, range) {
      const a = domPointToOffset(body, range.startContainer, range.startOffset);
      const b = range.collapsed ? a : domPointToOffset(body, range.endContainer, range.endOffset);
      return { from: Math.min(a, b), to: Math.max(a, b) };
    }
    function setDomRange(body, from, to = from, isTitle = false) {
      const s = document.getSelection();
      if (!s) return;
      const a = isTitle ? offsetToTextPoint(body, from) : offsetToDomPoint(body, from);
      const b = to === from ? a : isTitle ? offsetToTextPoint(body, to) : offsetToDomPoint(body, to);
      const r = document.createRange();
      r.setStart(a.node, a.offset);
      r.setEnd(b.node, b.offset);
      s.removeAllRanges();
      s.addRange(r);
    }
    function selection() {
      const s = document.getSelection();
      if (!s?.rangeCount) return null;
      const r = s.getRangeAt(0);
      const n = r.commonAncestorContainer;
      const which = (n.nodeType === 1 ? n : n.parentElement)?.closest('.hText,.bodyText');
      if (!which || !root.contains(which)) return null;
      const sid = which.closest('.clause')?.dataset.sid;
      if (!sid) return null;
      if (which.classList.contains('hText')) {
        const a = textPointToOffset(which, r.startContainer, r.startOffset);
        const b = r.collapsed ? a : textPointToOffset(which, r.endContainer, r.endOffset);
        return { sid, isTitle: true, from: Math.min(a, b), to: Math.max(a, b) };
      }
      const { from, to } = bodyTreeRange(which, r);
      return { sid, isTitle: false, from, to };
    }
    function restoreSelection(sel) {
      if (!sel || !sel.sid) return;
      const node = section(sel.sid)?.querySelector(sel.isTitle ? '.hText' : '.bodyText');
      if (!node) return;
      node.focus({ preventScroll: true });
      const maxLen = sel.isTitle ? node.textContent.length : Tree.length(Tree.parse(extract(node)));
      const from = Math.max(0, Math.min(maxLen, sel.from));
      const to = Math.max(0, Math.min(maxLen, sel.to));
      setDomRange(node, from, to, sel.isTitle);
      capture();
    }
    function capture() {
      const s = document.getSelection();
      if (!s?.rangeCount) return;
      const r = s.getRangeAt(0),
        n = r.commonAncestorContainer;
      const body = (n.nodeType === 1 ? n : n.parentElement)?.closest('.bodyText');
      if (!body || !root.contains(body)) return;
      if (body.closest('.clause')?.dataset.sid === active()) {
        const offsets = bodyTreeRange(body, r);
        last = { range: r.cloneRange(), body, from: offsets.from, to: offsets.to };
      }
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
        isTitle ? Tree.cleanHeading(which.textContent) : Tree.serialize(Tree.parse(extract(which))),
      );
      capture();
    }
    function renderBodyTree(body, tree) {
      const dict = dictMap();
      const text = Tree.serialize(tree);
      const runs = C.marked({ fields: [...dict.values()], sections: sectionList() }, { text });
      body.innerHTML = runs.map((v) => runHtml(v, true, dict)).join('');
      if (text.endsWith('\n') && !body.querySelector('br[data-tail]')) {
        const br = document.createElement('br');
        br.dataset.tail = '';
        body.appendChild(br);
      }
    }
    function applyBodyTx(body, result) {
      if (!result.changed && result.from === result.to) {
        setDomRange(body, result.from, result.to);
        capture();
        return;
      }
      renderBodyTree(body, result.tree);
      body.focus({ preventScroll: true });
      setDomRange(body, result.from, result.to);
      emit(body);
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
    function insertText(node, text) {
      const s = document.getSelection();
      if (!s?.rangeCount) return;
      const r = s.getRangeAt(0);
      if (!node.contains(r.commonAncestorContainer)) return;
      const tree = Tree.parse(extract(node));
      const { from, to } = bodyTreeRange(node, r);
      const res = Tree.insertText(tree, from, to, text);
      if (Tree.serialize(res.tree).length > 30000) {
        alert('تجاوز النصّ حدّ البند الواحد: 30 ألف محرف.');
        return;
      }
      applyBodyTx(node, res);
    }
    function insert(f) {
      const sid = active(),
        body = section(sid)?.querySelector('.bodyText');
      if (!body) throw new Error('اختر بندًا أولًا');
      let tree = Tree.parse(extract(body));
      let from, to;
      if (last && last.body === body && body.contains(last.range.commonAncestorContainer)) {
        from = Tree.clampOffset(tree, last.from);
        to = Tree.clampOffset(tree, last.to);
      } else {
        const raw = Tree.serialize(tree);
        if (C.norm(raw) && !/[\s]$/.test(raw)) {
          const endPos = Tree.length(tree);
          tree = Tree.insertText(tree, endPos, endPos, ' ').tree;
        }
        from = to = Tree.length(tree);
      }
      const res = Tree.insertField(tree, from, to, f.id);
      const text = Tree.serialize(res.tree);
      last = null;
      return { sid, text, from: res.from, to: res.to };
    }
    function insertPlain(rawText) {
      const sid = active(),
        body = section(sid)?.querySelector('.bodyText');
      if (!body) throw new Error('اختر بندًا أولًا');
      let tree = Tree.parse(extract(body));
      let from, to;
      if (last && last.body === body && body.contains(last.range.commonAncestorContainer)) {
        from = Tree.clampOffset(tree, last.from);
        to = Tree.clampOffset(tree, last.to);
      } else {
        const raw = Tree.serialize(tree);
        if (C.norm(raw) && !/[\s]$/.test(raw)) {
          const endPos = Tree.length(tree);
          tree = Tree.insertText(tree, endPos, endPos, ' ').tree;
        }
        from = to = Tree.length(tree);
      }
      const res = Tree.insertText(tree, from, to, rawText);
      const text = Tree.serialize(res.tree);
      last = null;
      return { sid, text, from: res.from, to: res.to };
    }
    function bold() {
      capture();
      const t = last;
      if (!t || !root.contains(t.body) || t.body.closest('.clause').dataset.sid !== active()) {
        alert('حدّد عبارة من نصّ بند واحد ثم اضغط عريض.');
        return;
      }
      const tree = Tree.parse(extract(t.body));
      const from = Tree.clampOffset(tree, t.from);
      const to = Tree.clampOffset(tree, t.to);
      if (from === to) {
        alert('حدّد عبارة من نصّ بند واحد ثم اضغط عريض.');
        return;
      }
      const res = Tree.toggleBold(tree, from, to);
      t.body.focus({ preventScroll: true });
      if (!res.changed) {
        setDomRange(t.body, res.from, res.to);
        capture();
        return;
      }
      applyBodyTx(t.body, res);
    }
    function formatFieldPlain(key) {
      if (key.startsWith('ref.')) {
        const idx = sectionList().findIndex((s) => s.id === key.slice(4));
        return idx >= 0 ? C.prefix(idx) : '[إحالة مفقودة]';
      }
      const f = dictMap().get(key);
      if (!f) return '[' + key + ']';
      return C.norm(f.value) ? C.format(f) : f.required ? '[' + f.label + ']' : '—';
    }
    function shouldInterceptDelete(body, direction) {
      const s = document.getSelection();
      if (!s?.rangeCount) return null;
      const r = s.getRangeAt(0);
      if (!body.contains(r.commonAncestorContainer)) return null;
      const tree = Tree.parse(extract(body));
      const { from, to } = bodyTreeRange(body, r);
      if (from !== to) return { tree, from, to };
      const targetPos = direction === 'forward' ? from : from - 1;
      if (targetPos < 0 || targetPos >= Tree.length(tree)) return null;
      const frag = Tree.slice(tree, targetPos, targetPos + 1);
      const isAtom = frag.paragraphs.length > 1 || frag.paragraphs[0].some((n) => n.type === 'field');
      return isAtom ? { tree, from, to } : null;
    }
    function selectionSpansAtom(body) {
      const s = document.getSelection();
      if (!s?.rangeCount) return false;
      const r = s.getRangeAt(0);
      if (r.collapsed || !body.contains(r.commonAncestorContainer)) return false;
      const tree = Tree.parse(extract(body));
      const { from, to } = bodyTreeRange(body, r);
      if (from >= to) return false;
      const frag = Tree.slice(tree, from, to);
      return frag.paragraphs.length > 1 || frag.paragraphs[0].some((n) => n.type === 'field');
    }
    root.addEventListener('compositionstart', () => {
      composing = true;
    });
    root.addEventListener('compositionend', (e) => {
      composing = false;
      const h = e.target.closest?.('.hText');
      if (h) {
        const cleaned = Tree.cleanHeading(h.textContent);
        if (h.innerHTML !== esc(cleaned) || h.textContent !== cleaned) {
          const sel = selection();
          h.textContent = cleaned;
          const pos = sel?.isTitle ? Math.min(sel.to, cleaned.length) : cleaned.length;
          setDomRange(h, pos, pos, true);
        }
        emit(h);
        return;
      }
      const n = e.target.closest?.('.bodyText');
      if (n && !n.textContent.endsWith('\n')) {
        n.querySelectorAll('br[data-tail]').forEach((el) => el.remove());
      }
      emit(e.target);
    });
    root.addEventListener('focusin', (e) => {
      const id = e.target.closest('.clause')?.dataset.sid;
      if (id) select(id);
    });
    root.addEventListener('click', (e) => {
      const field = e.target.closest('[data-token]'),
        refChip = e.target.closest('[data-ref]'),
        id = e.target.closest('.clause')?.dataset.sid;
      if (id) select(id);
      if (field) {
        e.preventDefault();
        pick(field.dataset.token);
      } else if (refChip && typeof pickRef === 'function') {
        e.preventDefault();
        pickRef(refChip.dataset.ref);
      }
    });
    root.addEventListener('input', (e) => {
      if (composing || e.isComposing) return;
      const h = e.target.closest('.hText');
      if (h) {
        const cleaned = Tree.cleanHeading(h.textContent);
        if (h.innerHTML !== esc(cleaned) && h.textContent !== cleaned) {
          const sel = selection();
          h.textContent = cleaned;
          if (sel?.isTitle) setDomRange(h, Math.min(sel.from, cleaned.length), Math.min(sel.to, cleaned.length), true);
        }
        emit(h);
        return;
      }
      const n = e.target.closest('.bodyText');
      if (n && !n.textContent.endsWith('\n'))
        n.querySelectorAll('br[data-tail]').forEach((el) => el.remove());
      emit(e.target);
    });
    root.addEventListener('beforeinput', (e) => {
      const n = e.target.closest('.hText,.bodyText');
      if (!n) return;
      if (e.inputType === 'historyUndo' || e.inputType === 'historyRedo') {
        e.preventDefault();
        if (typeof undo === 'function') undo(e.inputType === 'historyRedo');
        return;
      }
      if (e.inputType === 'insertFromDrop' || e.inputType === 'deleteByDrag') {
        e.preventDefault();
        return;
      }
      if (
        [
          'formatBold',
          'formatItalic',
          'formatUnderline',
          'formatStrikeThrough',
          'formatFontName',
          'formatFontSize',
          'formatForeColor',
          'formatBackColor',
        ].includes(e.inputType)
      ) {
        e.preventDefault();
        if (e.inputType === 'formatBold' && n.classList.contains('bodyText')) bold();
        return;
      }
      if (e.inputType === 'insertParagraph' || e.inputType === 'insertLineBreak') {
        e.preventDefault();
        if (n.classList.contains('hText')) focusSection(n.closest('.clause').dataset.sid);
        else insertText(n, '\n');
        return;
      }
      if (
        !composing &&
        !e.isComposing &&
        n.classList.contains('bodyText') &&
        e.inputType === 'insertText' &&
        typeof e.data === 'string' &&
        e.data.length > 0 &&
        selectionSpansAtom(n)
      ) {
        e.preventDefault();
        insertText(n, e.data);
        return;
      }
      if (
        !composing &&
        !e.isComposing &&
        n.classList.contains('bodyText') &&
        (e.inputType === 'deleteContentBackward' || e.inputType === 'deleteContentForward')
      ) {
        const dir = e.inputType === 'deleteContentForward' ? 'forward' : 'backward';
        const hit = shouldInterceptDelete(n, dir);
        if (hit) {
          e.preventDefault();
          applyBodyTx(n, Tree.deleteRange(hit.tree, hit.from, hit.to, dir));
        }
      }
    });
    root.addEventListener('keydown', (e) => {
      if (e.target.closest('[data-token]') && ['Enter', ' '].includes(e.key)) {
        e.preventDefault();
        pick(e.target.closest('[data-token]').dataset.token);
      } else if (e.target.closest('[data-ref]') && ['Enter', ' '].includes(e.key) && typeof pickRef === 'function') {
        e.preventDefault();
        pickRef(e.target.closest('[data-ref]').dataset.ref);
      }
    });
    function handleCopyCut(e) {
      const body = e.target.closest('.bodyText');
      if (!body) return;
      const s = document.getSelection();
      if (!s?.rangeCount) return;
      const r = s.getRangeAt(0);
      if (r.collapsed || !body.contains(r.commonAncestorContainer)) return;
      const tree = Tree.parse(extract(body));
      const { from, to } = bodyTreeRange(body, r);
      if (from >= to) return;
      const frag = Tree.slice(tree, from, to);
      const plain = Tree.slicePlain(frag, formatFieldPlain);
      e.preventDefault();
      e.clipboardData?.setData('text/plain', plain);
      e.clipboardData?.setData('application/x-matn-fragment', JSON.stringify(frag));
      if (e.type === 'cut') applyBodyTx(body, Tree.deleteRange(tree, from, to));
    }
    root.addEventListener('copy', handleCopyCut);
    root.addEventListener('cut', handleCopyCut);
    root.addEventListener('paste', (e) => {
      const node = e.target.closest('.bodyText,.hText');
      if (!node) return;
      e.preventDefault();
      if (node.classList.contains('hText')) {
        const text = Tree.cleanHeading(e.clipboardData?.getData('text/plain') || '');
        if (!text) return;
        const s = document.getSelection();
        if (!s?.rangeCount) return;
        const r = s.getRangeAt(0);
        if (!node.contains(r.commonAncestorContainer)) return;
        const a = textPointToOffset(node, r.startContainer, r.startOffset);
        const b = r.collapsed ? a : textPointToOffset(node, r.endContainer, r.endOffset);
        const from = Math.min(a, b);
        const to = Math.max(a, b);
        const cur = node.textContent;
        const next = Tree.cleanHeading(cur.slice(0, from) + text + cur.slice(to));
        if (next.length > 150) {
          alert('تجاوز العنوان الحد الأقصى: 150 محرفًا.');
          return;
        }
        node.textContent = next;
        const caret = Math.min(next.length, from + text.length);
        setDomRange(node, caret, caret, true);
        emit(node);
        return;
      }
      const rawFrag = e.clipboardData?.getData('application/x-matn-fragment');
      if (rawFrag) {
        try {
          const frag = JSON.parse(rawFrag);
          if (frag?.type === 'fragment' && Array.isArray(frag.paragraphs)) {
            const s = document.getSelection();
            if (!s?.rangeCount) return;
            const r = s.getRangeAt(0);
            if (!node.contains(r.commonAncestorContainer)) return;
            const tree = Tree.parse(extract(node));
            const { from, to } = bodyTreeRange(node, r);
            const allowed = new Set([
              ...dictMap().keys(),
              ...sectionList().map((sec) => 'ref.' + sec.id),
            ]);
            const res = Tree.insertFragment(tree, from, to, frag, allowed);
            if (Tree.serialize(res.tree).length > 30000) {
              alert('تجاوز النصّ حدّ البند الواحد: 30 ألف محرف.');
              return;
            }
            applyBodyTx(node, res);
            return;
          }
        } catch {}
      }
      const text = Tree.sanitizeText(e.clipboardData?.getData('text/plain') || '');
      if (!text) return;
      if (text.length > 30000) {
        alert('تجاوز النصّ حدّ البند الواحد: 30 ألف محرف.');
        return;
      }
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
      insertPlain,
      capture,
      bold,
      selection,
      restoreSelection,
      reset: () => {
        last = null;
      },
    };
  }
  global.MatnSurface = { create, paperHTML, esc };
})(globalThis);
