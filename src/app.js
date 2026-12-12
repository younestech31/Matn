/* Matn — independent, locally runnable Arabic contract editor (research prototype). */
(function () {
  'use strict';
  const C = MatnCore,
    T = MatnTemplates,
    S = MatnSurface,
    G = MatnGrammar,
    P = MatnParties,
    DI = MatnDocxImport;
  const { esc } = S;
  const {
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
  } = MatnUI;
  const media = matchMedia('(max-width:900px)');
  let store,
    session,
    activeId = '',
    auditMode = false,
    assessment,
    zoom = 100,
    dragged = '';
  let chosenRevision = 0,
    previewPin = null,
    proposals = [],
    proposalState = null,
    templateChoices = [],
    switches = 0,
    pendingDocxDiff = null,
    editingPartyId = '';
  const doc = () => session.doc;
  const docRules = () => session.record?.meta?.sectionRules || {};
  const docPartyRoles = () => session.record?.meta?.partyRoles || {};
  const docApprovals = () => session.record?.approvals || [];
  function effectiveBundle(raw = doc(), r = session.record) {
    const rules = r?.meta?.sectionRules || {};
    const applied = G.applyRules(raw, rules);
    const assess = C.assess(applied.doc);
    const errors = [...applied.errors, ...assess.errors];
    return {
      doc: applied.doc,
      hiddenIds: new Set(applied.hiddenIds),
      ruleErrors: applied.errors,
      assess: { ...assess, errors, ready: !errors.length },
    };
  }
  async function sha256Hex(bytes) {
    try {
      if (!bytes || !globalThis.crypto?.subtle) return '';
      const digest = await crypto.subtle.digest('SHA-256', bytes);
      return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
    } catch {
      return '';
    }
  }
  const findField = (k) => doc().fields.find((f) => f.id === k);
  const findSection = (k) => doc().sections.find((s) => s.id === k);
  const inDoc = () => !!session?.record;
  const byId = (id) => document.getElementById(id);
  const number = (n) => String(n).padStart(2, '0');
  const alignNames = { right: 'يمين', center: 'وسط', left: 'يسار', justify: 'ضبط السطر' };
  const markId = (id) => `field-${id}`;
  const inputNode = (id) => byId(markId(id));
  const cleanName = (name) =>
    C.norm(name)
      .replace(/[/\\:*?"<>|\x00-\x1F]/g, '-')
      .slice(0, 65) || 'Matn';
  const currentName = (ext, rev = session.record.rev) =>
    `${cleanName(doc().ref || doc().title)}-r${rev}.${ext}`;
  function lastFile(id) {
    try {
      if (id) localStorage.setItem('matn-last-doc-v1', id);
      return localStorage.getItem('matn-last-doc-v1');
    } catch {
      return null;
    }
  }
  function failure(e) {
    if (e.message === 'STALE') {
      conflictDialog();
      return;
    }
    dialogError(e.message || 'تعذر تنفيذ العملية.');
  }
  const selectionByDoc = new WeakMap();
  function commitChange(fn, reason, group = '') {
    try {
      const changed = session.edit(fn, reason, group);
      if (changed) {
        const sel = surface.selection();
        if (sel) selectionByDoc.set(doc(), sel);
      }
      return changed;
    } catch (e) {
      renderAll();
      throw e;
    }
  }
  function setStatus(info) {
    const bad = info.stale || info.lastError,
      mode = info.stale
        ? 'هناك مراجعة أحدث'
        : info.lastError
          ? 'تعذّر الحفظ'
          : info.saving
            ? 'جارٍ الحفظ…'
            : info.dirty
              ? 'تعديلات غير محفوظة'
              : info.persistent
                ? 'محفوظ محليًا'
                : 'ذاكرة مؤقتة';
    const state = $('#saveStatus');
    state.innerHTML =
      ic(bad ? 'warn' : info.dirty || info.saving ? 'save' : info.persistent ? 'done' : 'clock', 18) +
      `<span>${mode}</span>`;
    state.classList.toggle('dirty', !!(bad || info.dirty || !info.persistent));
    state.title =
      mode +
      ' — ' +
      (info.persistent
        ? 'حفظ الآن (Ctrl+S)'
        : 'تضيع المسودة عند إغلاق العرض. نزّل المحرّر وافتحه في متصفحك.');
    $('#undoBtn').disabled = !info.canUndo;
    $('#redoBtn').disabled = !info.canRedo;
    $('.saveMark').textContent = info.stale ? 'مراجعة التعارض' : info.dirty ? 'حفظ الآن' : 'حفظ';
    $('#rev').innerHTML =
      `مراجعة <bdi>${info.rev}</bdi>${info.dirty ? ' *' : ''}${info.stale ? ' · تعارض' : !info.persistent ? ' · مؤقتة' : ''}`;
  }
  function setActive(id) {
    if (!findSection(id)) return;
    if (activeId !== id) {
      activeId = id;
      surface.reset();
    }
    $$('#paper .clause').forEach((x) => x.classList.toggle('active', x.dataset.sid === id));
    $$('#toc .tocrow').forEach((x) => {
      const on = x.dataset.sid === id;
      x.classList.toggle('active', on);
      x.querySelector('.goto').setAttribute('aria-current', on ? 'true' : 'false');
    });
    const idx = doc().sections.findIndex((s) => s.id === id);
    $('#sectionState').textContent = `البند ${idx + 1} من ${doc().sections.length}`;
    $('#alignBtn').innerHTML = ic(findSection(id)?.align || 'right') + ic('down', 12);
  }
  function gotoSection(id, focus = '') {
    if (!findSection(id)) return;
    closeRails();
    setActive(id);
    const node = surface.section(id);
    node?.scrollIntoView({ block: 'start', behavior: 'instant' });
    if (focus) surface.focusSection(id, focus === 'title');
  }
  function toc() {
    const sections = doc().sections;
    const rules = docRules();
    const { hiddenIds } = effectiveBundle();
    $('#count').textContent = sections.length;
    $('#toc').innerHTML = sections
      .map((s, i) => {
        const hasRule = !!rules[s.id];
        const isHidden = hiddenIds.has(s.id);
        return `<div class="tocrow${s.id === activeId ? ' active' : ''}${hasRule ? ' conditional' : ''}${isHidden ? ' cond-hidden' : ''}" data-sid="${s.id}" draggable="true"><button data-act="goto" class="goto" data-v="${s.id}" title="${esc(s.title)}${isHidden ? ' (مخفي حاليًا بالشرط)' : ''}"><span class="num">${number(i + 1)}</span><span class="toc-title">${esc(s.title || 'بلا عنوان')}</span></button><button class="iconbtn dots" data-act="sectionMenu" data-v="${s.id}" aria-label="خيارات البند ${i + 1}" title="خيارات البند">${ic('more', 16)}</button></div>`;
      })
      .join('');
  }
  function changeSection(sid, key, val) {
    try {
      const changed = commitChange(
        (d) => {
          d.sections.find((t) => t.id === sid)[key] = val;
        },
        key === 'title' ? 'تعديل عنوان البند' : 'تحرير البند',
        sid + '.' + key,
      );
      if (!changed) return;
      if (key === 'title') toc();
      stats();
    } catch (e) {
      failure(e);
    }
  }
  const surface = S.create({
    root: $('#paper'),
    active: () => activeId,
    change: changeSection,
    pick: pickField,
    alert: (s) => toast(s, true),
    select: setActive,
    undo: (forward) => undo(forward),
    fields: () => doc()?.fields || [],
  });
  function showRail(which) {
    if (!media.matches) return;
    $('#shade').hidden = false;
    $$('.rail').forEach((x) => x.classList.toggle('shown', x.id === which));
  }
  function closeRails() {
    for (const n of $$('.rail')) n.classList.remove('shown');
    $('#shade').hidden = true;
  }
  function tabs(audit, open = true) {
    const changed = auditMode !== audit;
    auditMode = audit;
    $('#issuesTab').classList.toggle('on', audit);
    $('#fieldsTab').classList.toggle('on', !audit);
    $('#fieldList').hidden = audit;
    $('#fieldSearchBar').hidden = audit;
    $('#audit').hidden = !audit;
    if (changed) $('#fieldScroll').scrollTop = 0;
    if (open) showRail('fields');
  }
  function pickField(key) {
    if (!findField(key)) {
      sourceDialog();
      return;
    }
    if ($('#fieldSearch').value) {
      $('#fieldSearch').value = '';
      fields();
    }
    tabs(false, true);
    const node = inputNode(key);
    if (!node) return;
    node.focus({ preventScroll: true });
    if (node.type !== 'date') node.select();
    node.closest('.fieldrow').scrollIntoView({ block: 'nearest' });
  }
  function selected(key) {
    surface.highlight(key);
    $$('.fieldrow').forEach((n) => n.classList.toggle('selected', n.dataset.fid === key));
  }
  const groupIcon = (group) =>
    /أطراف|هوية/.test(group)
      ? 'users'
      : /عقار|السكن|مؤجر/.test(group)
        ? 'house'
        : /البيع|الأجرة|الدين/.test(group)
          ? 'coins'
          : /مدة|تاريخ/.test(group)
            ? 'date'
            : 'doc';
  function fields() {
    const q = C.label($('#fieldSearch').value).toLowerCase();
    $('#clearSearch').hidden = !q;
    const groups = new Map();
    for (const f of doc().fields) {
      if (q && ![f.label, f.group, f.value, C.types[f.kind]].some((x) => x.toLowerCase().includes(q)))
        continue;
      if (!groups.has(f.group)) groups.set(f.group, []);
      groups.get(f.group).push(f);
    }
    const type = (f) => (f.kind === 'date' ? 'date' : 'text');
    $('#fieldList').innerHTML =
      [...groups]
        .map(
          ([group, list]) =>
            `<div class="fieldGroup"><div class="group-name">${ic(groupIcon(group), 16)}${esc(group)}</div>${list
              .map((f) => {
                const numeric = ['money', 'area', 'number', 'duration'].includes(f.kind);
                const isDate = type(f) === 'date';
                const value = isDate ? (C.valueCheck(f).error ? '' : f.value) : f.value;
                return `<div class="fieldrow" data-fid="${f.id}"><div class="field-label"><label for="${markId(f.id)}" title="${esc(C.types[f.kind])}">${esc(f.label)}${f.required ? '<span class="required" title="إلزامي">*</span>' : ''}</label><div class="field-actions"><button class="countLink" data-act="uses" data-v="${f.id}"></button><button class="iconbtn fieldEdit" data-act="fieldEdit" data-v="${f.id}" title="خصائص الحقل" aria-label="خصائص ${esc(f.label)}">${ic('settings', 15)}</button></div></div><input class="field-input" id="${markId(f.id)}" data-field="${f.id}" placeholder="${esc(f.label)}" value="${esc(value)}" type="${type(f)}" ${numeric ? 'inputmode="decimal"' : ''} autocomplete="off" dir="${numeric || f.kind === 'code' || isDate ? 'ltr' : 'rtl'}" maxlength="400" aria-describedby="hint-${f.id}"><div class="inline-hint" id="hint-${f.id}" hidden></div></div>`;
              })
              .join('')}</div>`,
        )
        .join('') ||
      `<div class="zero-state">${q ? 'لا توجد حقول مطابقة.' : 'لا توجد حقول بعد.'}<br>${q ? btn('resetSearch', 'عرض الكل', '', 'small ghost') : btn('fieldNew', 'إضافة حقل', 'plus', 'small ghost')}</div>`;
    if (assessment) fieldHints();
  }
  function fieldHints() {
    for (const row of $$('.fieldrow')) {
      const f = findField(row.dataset.fid);
      if (!f) continue;
      const n = assessment.counts.get(f.id) || 0;
      const link = $('.countLink', row);
      link.innerHTML = ic('link', 13) + `<bdi>${n}</bdi>`;
      link.title = n ? `عرض مواضع ${f.label} (${n})` : 'غير مستخدم • إدراج في البند الحالي';
      link.setAttribute('aria-label', link.title);
      link.classList.toggle('zero', !n);
      const e = C.valueCheck(f),
        err = n && e.error ? e.error : '';
      const h = $('.inline-hint', row);
      h.hidden = !err;
      h.textContent = err;
      const i = $('.field-input', row);
      i.classList.toggle('invalid', !!err);
      i.setAttribute('aria-invalid', err ? 'true' : 'false');
      i.setAttribute('aria-required', f.required ? 'true' : 'false');
    }
  }
  function auditItem(t) {
    const act = t.fid ? 'pick' : t.sid ? 'fixSection' : 'meta',
      key = t.fid || t.sid || '';
    return `<button class="issue" data-act="${act}" data-v="${esc(key)}">${ic('warn', 16)}<span>${esc(t.message)}</span></button>`;
  }
  function stats() {
    const bundle = effectiveBundle();
    const d = bundle.doc;
    assessment = bundle.assess;
    const a = assessment,
      ready = a.ready,
      n = a.errors.length,
      notes = a.notes.length,
      used = d.fields.filter((f) => a.counts.has(f.id));
    const filled = used.filter((f) => {
      const t = C.valueCheck(f);
      return !t.error && !t.empty;
    }).length;
    $('#wc').textContent =
      C.plain(d)
        .trim()
        .split(/\s+/u)
        .filter((x) => x && x !== '·').length + ' كلمة';
    $('#progressText').textContent = `${filled} / ${used.length}`;
    $('#progress').style.width = (used.length ? (100 * filled) / used.length : 0) + '%';
    $('#fieldCount').textContent = d.fields.length;
    $('#auditBadge').innerHTML = n + notes ? String(n + notes) : ic('checkCircle', 15);
    $('#auditBadge').classList.toggle('warn', !!(n + notes));
    $('#audit').innerHTML =
      `<div class="auditTop${ready ? '' : ' alert'}"><h3>${ic(ready ? 'checkCircle' : 'warn', 19)}${ready ? 'اجتاز الفحص البنيوي' : 'التصدير معلّق'}</h3><p>${ready ? 'يمكن إخراج مسودة للمراجعة. لا يشمل الفحص اعتماد الصياغة أو هوية الأطراف.' : 'صحّح الأخطاء المانعة قبل إخراج Word أو الطباعة. انقر على الخطأ للانتقال إليه.'}</p></div>` +
      (n
        ? `<h3 class="auditSub">أخطاء مانعة (${n})</h3>` + a.errors.map(auditItem).join('')
        : `<div class="issue pass">${ic('checkCircle', 16)}عنوان المستند ومرجعه مكتملان</div><div class="issue pass">${ic('checkCircle', 16)}عدد البنود المكتملة: ${d.sections.length}</div><div class="issue pass">${ic('checkCircle', 16)}مواضع الربط: ${a.spots.length} · الحقول: ${used.length}</div><div class="issue pass">${ic('checkCircle', 16)}الحقول المطلوبة المستخدمة مستوفاة</div>`) +
      (notes
        ? `<h3 class="auditSub">تنبيهات لا تمنع التصدير (${notes})</h3>` + a.notes.map(auditItem).join('')
        : '') +
      btn('resolve', 'مراجعة التكرارات', 'link', 'outline wideButton') +
      '<p class="sideNote">يشير شريط الاكتمال إلى الحقول المستخدمة ذات القيم السليمة. تظهر شرطة مكان الحقل الاختياري الفارغ.</p>';
    fieldHints();
  }
  function renderAll() {
    if (!doc()) return;
    const d = doc();
    if (!findSection(activeId)) activeId = d.sections[0].id;
    $('#docName').textContent = d.title || 'بلا عنوان';
    $('#titleEdit').title = (d.ref || 'بدون مرجع') + ' • تعديل بيانات المستند';
    document.title = (d.title || 'مسودة') + ' — مَتْن';
    toc();
    surface.render(d);
    fields();
    setActive(activeId);
    stats();
    setStatus(session.info());
  }
  function resetView() {
    closeDialog();
    hideMenu();
    closeRails();
    activeId = doc().sections[0].id;
    $('#fieldSearch').value = '';
    tabs(false, false);
    previewPin = null;
    chosenRevision = 0;
    lastFile(session.record.id);
    renderAll();
    $('#fieldScroll').scrollTop = 0;
    $('#paperScroll').scrollTop = 0;
    $('.outline-scroll').scrollTop = 0;
  }
  function advanceRevision() {
    if (session.info().stale) {
      conflictDialog();
      return false;
    }
    return true;
  }
  async function manualSave() {
    if (!advanceRevision()) return;
    const old = session.record.rev,
      r = await session.verified();
    toast(
      store.persistent
        ? r.rev === old
          ? 'لا تغييرات جديدة · المراجعة ' + r.rev
          : 'حُفظت المراجعة ' + r.rev
        : 'حفظ مؤقّت فقط. افتح ملف المحرّر في متصفح مستقل للحفظ الدائم.',
      !store.persistent,
    );
  }
  function undo(forward = false) {
    const curSel = surface.selection();
    if (curSel && doc()) selectionByDoc.set(doc(), curSel);
    if (session.rewind(forward)) {
      const savedSel = selectionByDoc.get(doc());
      if (savedSel && findSection(savedSel.sid)) activeId = savedSel.sid;
      renderAll();
      if (savedSel && findSection(savedSel.sid)) surface.restoreSelection(savedSel);
    }
  }
  function moveSection(sid, to) {
    const from = doc().sections.findIndex((s) => s.id === sid);
    if (from < 0 || to < 0 || to >= doc().sections.length || from === to) return;
    commitChange((d) => {
      const [s] = d.sections.splice(from, 1);
      d.sections.splice(to, 0, s);
    }, 'إعادة ترتيب البنود');
    activeId = sid;
    renderAll();
    gotoSection(sid);
  }
  function sectionMenu(b, id) {
    const index = doc().sections.findIndex((s) => s.id === id);
    setActive(id);
    menu(b, [
      item('titleFocus', 'تعديل العنوان', 'pen', id),
      item('addAfter', 'إضافة بند بعده', 'plus', id),
      item('copySection', 'تكرار البند', 'copy', id),
      item('sectionRule', 'شرط ظهور البند', 'settings', id, docRules()[id] ? 'مفعّل' : ''),
      null,
      item('moveUp', 'نقل لأعلى', 'arrowUp', id, '', '', index < 1),
      item('moveDown', 'نقل لأسفل', 'arrowDown', id, '', '', index >= doc().sections.length - 1),
      null,
      item('deleteSection', 'حذف البند', 'trash', id, '', 'red', doc().sections.length === 1),
    ]);
  }
  function addSection(after = '') {
    modalOpen({
      title: 'إضافة بند',
      icon: 'plus',
      initial: '#secName',
      body:
        input('secName', 'عنوان البند', '', { max: 150, ph: 'مثال: شروط التسليم' }) +
        `<label class="formlabel">النصّ الأوّلي <span class="muted">(اختياري)</span><textarea id="secBody" maxlength="30000" placeholder="اكتب فقرة، أو ضع [اسم الحقل] لإدراج متغيّر مرتبط…"></textarea></label><p class="tiny">${after ? 'يُدرج بعد «' + esc(findSection(after)?.title) + '».' : 'يُضاف في نهاية العقد.'} يمكنك إعادة ترتيبه من الفهرس.</p>`,
      foot: btn('doAdd', 'إضافة البند', 'plus', 'primary', after) + cancel(),
    });
  }
  function doAdd(after) {
    const title = C.label($('#secName').value),
      text = $('#secBody').value;
    if (!title) throw new Error('أدخل عنوان البند أولًا');
    const part = C.readSource(doc(), '# ' + title + '\n' + text);
    if (part.sections.length !== 1) throw new Error('لإضافة أكثر من بند افتح المصدر النصّي.');
    const id = 's' + C.id(),
      s = { ...part.sections[0], id, align: 'right' };
    commitChange((d) => {
      d.fields = part.fields;
      const i = after ? d.sections.findIndex((x) => x.id === after) + 1 : d.sections.length;
      d.sections.splice(i, 0, s);
    }, 'إضافة بند');
    closeDialog();
    activeId = id;
    renderAll();
    gotoSection(id, 'text');
  }
  function copySection(id) {
    const next = 's' + C.id();
    commitChange((d) => {
      const i = d.sections.findIndex((s) => s.id === id);
      const o = d.sections[i];
      d.sections.splice(i + 1, 0, { ...o, id: next, title: o.title.slice(0, 140) + ' (نسخة)' });
    }, 'تكرار بند');
    activeId = next;
    renderAll();
    gotoSection(next, 'title');
  }
  function confirmDelete(id) {
    if (doc().sections.length < 2) throw new Error('اترك بندًا واحدًا على الأقل.');
    modalOpen({
      title: 'حذف البند؟',
      icon: 'trash',
      size: 'narrow',
      body: `<p class="explain">سيُحذف «${esc(findSection(id).title)}» ونصّه من المسودة. ستبقى تعريفات الحقول ويمكنك التراجع عن الحذف.</p>`,
      foot: btn('doDel', 'حذف البند', 'trash', 'danger', id) + cancel(),
    });
  }
  function deleteSection(id) {
    let idx = doc().sections.findIndex((s) => s.id === id);
    if (idx < 0) return;
    commitChange((d) => {
      d.sections.splice(idx, 1);
    }, 'حذف بند');
    activeId = doc().sections[Math.max(0, idx - 1)].id;
    closeDialog();
    renderAll();
    gotoSection(activeId);
  }
  function metaDialog() {
    modalOpen({
      title: 'بيانات المستند',
      icon: 'pen',
      body:
        input('docTitle', 'عنوان العقد', doc().title) +
        input('docRef', 'المرجع المحلي', doc().ref, {
          max: 60,
          dir: 'auto',
          note: 'مرجع تنظيمي للمسودة، وليس رقم فهرسة رسمية.',
        }) +
        `<div class="notice">تظل جميع المخرجات مسودّات للمراجعة. لا تُستخدم بيانات أشخاص أو ملفات حقيقية في التجربة.</div>`,
      foot: btn('saveMeta', 'تطبيق التعديل', 'check', 'primary') + cancel(),
      initial: '#docTitle',
    });
  }
  function saveMeta() {
    let title = C.label($('#docTitle').value),
      ref = C.label($('#docRef').value);
    if (!title || !ref) throw new Error('اكتب العنوان والمرجع معًا.');
    commitChange((d) => {
      d.title = title;
      d.ref = ref;
    }, 'تحديث بيانات المستند');
    closeDialog();
    renderAll();
  }
  function sourceDialog() {
    modalOpen({
      title: 'المصدر النصّي',
      icon: 'code',
      size: 'wide',
      body:
        '<p class="explain">ابدأ كل بند بعلامة # ومسافة. تحيط الأقواس [ ] باسم الحقل، و** ** بالنص العريض. التسمية المتطابقة تشير إلى الحقل نفسه؛ غيّر التسمية من خصائص الحقل للاحتفاظ بقيمته.</p><label class="formlabel"><textarea class="source" id="sourceText" spellcheck="false" aria-label="تحرير المصدر" maxlength="250000">' +
        esc(C.source(doc())) +
        '</textarea></label><p class="muted">ينشئ الاسم الجديد حقلًا نصيًا مطلوبًا. تبقى الحقول غير المستخدمة في القائمة حتى حذفها يدويًا.</p>',
      foot: btn('saveSource', 'تطبيق على المسودة', 'check', 'primary') + cancel(),
    });
  }
  function saveSource() {
    const text = $('#sourceText').value;
    if (text !== C.source(doc())) {
      const d = C.readSource(doc(), text);
      commitChange(() => d, 'تحديث المصدر النصّي');
    }
    closeDialog();
    renderAll();
    closeRails();
    toast('تحدّث النص والفهرس.');
  }
  function zoomTo(value) {
    zoom = Math.min(150, Math.max(75, Math.round(value)));
    $('#zoomRead').textContent = zoom + '%';
    $('#paper').style.zoom = String(zoom / 100);
  }
  function insertMenu(b) {
    surface.capture();
    menu(
      b,
      [
        'حقول في ' + (findSection(activeId)?.title || 'البند الحالي'),
        ...doc().fields.map((f) => item('insertField', f.label, 'braces', f.id, C.types[f.kind])),
        null,
        'إحالة ديناميكية إلى بند',
        ...doc().sections.map((s, i) =>
          item('insertRef', s.title || C.prefix(i), 'link', s.id, C.prefix(i)),
        ),
        null,
        item('fieldNew', 'تعريف حقل جديد', 'plus'),
      ],
      true,
    );
  }
  function fieldDialog(id = '') {
    const f = findField(id),
      fresh = !f,
      options = Object.entries(C.types)
        .map(
          ([key, name]) =>
            `<option value="${key}"${(f?.kind || 'text') === key ? ' selected' : ''}>${name}</option>`,
        )
        .join('');
    if (fresh) surface.capture();
    const body =
      input('fieldName', 'اسم الحقل', f?.label || '', { max: 70, ph: 'مثال: اسم الممثّل' }) +
      `<div class="pair"><label class="formlabel">نوع القيمة<select id="fieldType">${options}</select></label>` +
      input('fieldGroup', 'المجموعة', f?.group || 'حقول إضافية', { max: 40 }) +
      `</div><label class="checkbox"><input id="fieldRequired" type="checkbox" ${f?.required === false ? '' : 'checked'}> مطلوب قبل التصدير عند استخدامه</label><hr>` +
      (fresh
        ? `<p class="notice">سيُدرج في «${esc(findSection(activeId).title)}» عند المؤشر أو في نهاية البند، ثم تُدخل قيمته من لوحة البيانات.</p>`
        : `<p class="notice">الارتباط بالمعرّف ثابت في جميع المواضع (${assessment.counts.get(f.id) || 0}). تتغيّر التسمية دون فصل القيم. تغيير النوع لا يحوّل القيمة القديمة تلقائيًا.</p>`);
    modalOpen({
      title: fresh ? 'تعريف حقل جديد' : 'خصائص الحقل',
      icon: 'braces',
      initial: '#fieldName',
      body,
      foot:
        btn('saveField', fresh ? 'إنشاء وإدراج' : 'تحديث الخصائص', 'check', 'primary', id) +
        cancel() +
        (!fresh
          ? '<span class="spacer"></span>' + btn('fieldDelete', 'إزالة', 'trash', 'redText', id)
          : ''),
    });
  }
  function saveField(id) {
    const name = C.label($('#fieldName').value),
      group = C.label($('#fieldGroup').value) || 'حقول إضافية',
      kind = $('#fieldType').value,
      required = $('#fieldRequired').checked;
    if (!name || /[\[\]{}]/.test(name)) throw new Error('اختر اسمًا غير فارغ بلا أقواس ربط.');
    if (doc().fields.some((f) => f.label === name && f.id !== id))
      throw new Error('الاسم مستخدم. أدرج الحقل الموجود أو ميّز بين الصفتين.');
    const old = findField(id),
      f = { id: id || 'f' + C.id(), label: name, kind, group, required, value: old?.value || '' };
    if (!old) {
      insertField(f, true);
      return;
    }
    commitChange((d) => {
      d.fields[d.fields.findIndex((x) => x.id === id)] = f;
    }, 'تحديث حقل');
    closeDialog();
    renderAll();
    pickField(id);
  }
  function insertField(f, isNew = false) {
    if (!f) throw new Error('اختر حقلًا صحيحًا');
    const x = surface.insert(f);
    commitChange(
      (d) => {
        if (isNew) d.fields.push(f);
        d.sections.find((s) => s.id === x.sid).text = x.text;
      },
      isNew ? 'تعريف وإدراج حقل' : 'ربط حقل',
    );
    closeDialog();
    renderAll();
    gotoSection(x.sid);
    if (isNew) pickField(f.id);
    else {
      const nextSel = { sid: x.sid, isTitle: false, from: x.from, to: x.to };
      selectionByDoc.set(doc(), nextSel);
      surface.restoreSelection(nextSel);
      highlightUse(f.id);
      toast('أُدرج حقل «' + f.label + '».');
    }
  }
  function askRemove(id) {
    const f = findField(id),
      n = assessment.counts.get(id) || 0;
    modalOpen({
      title: 'إزالة الحقل؟',
      size: 'narrow',
      icon: 'trash',
      body: `<p class="explain">ستزيل «${esc(f.label)}» وقيمته${n ? ' وكل مواضعه (' + n + ') من النص. تحقّق من سلامة الفقرات بعد الحذف.' : '. لا توجد له مواضع مرتبطة.'}</p>`,
      foot: btn('removeField', 'إزالة الحقل', 'trash', 'danger', id) + cancel(),
    });
  }
  function removeField(id) {
    commitChange((d) => {
      d.fields = d.fields.filter((f) => f.id !== id);
      for (let s of d.sections) {
        s.text = s.text
          .split('{{' + id + '}}')
          .join('')
          .replace(/\*\*\*\*/g, '');
      }
    }, 'إزالة حقل ومواضعه');
    closeDialog();
    renderAll();
  }
  function usages(b, key) {
    const occurrences = C.uses(doc(), key),
      f = findField(key);
    menu(
      b,
      [
        `${f.label} · ${occurrences.length} مواضع`,
        ...occurrences.map((o) =>
          item(
            'spot',
            doc().sections[o.section].title || C.prefix(o.section),
            'link',
            String(o.position),
            C.prefix(o.section),
          ),
        ),
        null,
        item('insertField', 'إدراج في البند الحالي', 'plus', key),
        item('fieldEdit', 'خصائص الحقل', 'settings', key),
      ],
      true,
    );
  }
  function markUse(el) {
    if (!el) return;
    el.classList.add('just-found');
    setTimeout(() => el.classList.remove('just-found'), 2000);
  }
  function highlightUse(key) {
    markUse(
      $$('[data-token]', surface.section(activeId))
        .filter((x) => x.dataset.token === key)
        .at(-1),
    );
  }
  function showSpot(pos) {
    const o = assessment.spots[Number(pos)];
    if (!o) return;
    closeRails();
    setActive(o.sid);
    const n = $$('#paper [data-token]')[Number(pos)];
    if (n) {
      n.scrollIntoView({ block: 'center' });
      markUse(n);
    } else gotoSection(o.sid);
  }
  /* Multiple proposed values are staged inside the dialog. Neither document nor
   revision changes before an all-or-nothing, conflict-free acceptance. */
  function proposalDialog() {
    const d = doc(),
      repeat = d.fields.filter((f) => (assessment.counts.get(f.id) || 0) > 1);
    const isLab =
      repeat.length === 2 &&
      repeat[0].id === 'name' &&
      repeat[1].id === 'reference' &&
      C.uses(d, 'name').length === 2 &&
      C.uses(d, 'reference').length === 2;
    proposals = [];
    const body = repeat.length
      ? `<p class="explain">قارن المقترحات لكل موضع قبل توحيدها. الفراغ يعني «لا اقتراح» ولا يمحو قيمة قائمة. إذا اختلفت قيمتان يتوقف تطبيق <b>المجموعة كلها</b> إلى أن تختار قيمة واحدة.</p>` +
        (isLab
          ? `<div class="subtab" dir="ltr" id="caseBar">${['A', 'B', 'C'].map((key, i) => `<button class="testSel" data-v="${key}" data-act="case">${key} · ${['قيمة واحدة', 'تعارض', 'عكس الترتيب'][i]}</button>`).join('')}</div>`
          : '') +
        repeat
          .map(
            (f) =>
              `<section class="resolvebox" data-proposal="${f.id}"><h3>${ic('link', 16)}${esc(f.label)}<span class="number">${assessment.counts.get(f.id)}</span></h3><div class="choice-grid">${C.uses(
                d,
                f.id,
              )
                .map((o, i) => {
                  const idx = proposals.length;
                  proposals.push({ key: f.id, value: f.value });
                  return `<label>${i + 1}. ${esc(d.sections[o.section].title || C.prefix(o.section))}<input dir="auto" id="proposal-${idx}" type="${f.kind === 'date' ? 'date' : 'text'}" value="${esc(f.value)}" maxlength="400" data-prop="${idx}" placeholder="لا اقتراح"></label>`;
                })
                .join('')}</div><div class="resolution"></div></section>`,
          )
          .join('')
      : '<div class="zero-state">لم يتكرّر أي حقل. أدرج حقلًا قائمًا في بند آخر أو افتح «تجربة التكرار» من مستند جديد.</div>';
    modalOpen({
      title: 'مراجعة القيم المتكرّرة',
      icon: 'link',
      size: 'wide',
      body,
      foot:
        (repeat.length
          ? btn('applyProposals', 'اعتماد المقترحات', 'check', 'primary', '', 'id="applyProposals"')
          : btn('insertExisting', 'إدراج حقل', 'braces', 'primary')) + cancel(),
    });
    if (repeat.length) refreshProposals();
  }
  function refreshProposals() {
    const form = $$('[data-prop]', modal);
    form.forEach((n) => {
      proposals[Number(n.dataset.prop)].value = n.value;
    });
    const result = (proposalState = C.reconcile(doc(), proposals));
    for (const section of $$('[data-proposal]', modal)) {
      const key = section.dataset.proposal,
        f = findField(key),
        clash = result.conflicts.find((t) => t.key === key);
      const bad = proposals
        .filter((p) => p.key === key && p.value.trim())
        .map((p) => C.valueCheck(f, p.value))
        .find((v) => v.error);
      section.classList.toggle('blocked', !!(clash || bad));
      $('.resolution', section).innerHTML =
        (clash
          ? '<span>قيم مختلفة للحقل نفسه. اختر إحداها لتوحيد كل المواضع:</span>' +
            clash.values
              .map(
                (v, i) =>
                  `<button class="btn small outline" data-act="unify" data-v="${key}" data-choice="${i}"><bdi>${esc(v)}</bdi></button>`,
              )
              .join('')
          : '') + (bad ? `<span>${esc(bad.error)}</span>` : '');
    }
    const save = $('#applyProposals');
    save.disabled = !result.ok;
    dialogError(result.ok ? '' : 'لم يتغيّر المستند. عالج التعارض أو صحّح النوع أولًا.');
  }
  function chooseCase(k) {
    const a = 'طرف تجريبي ألف',
      b = 'طرف تجريبي باء',
      r = 'REF-Q7M4';
    const cases = { A: [a, '', r, ''], B: [a, b, r, ''], C: [b, a, '', r] };
    if (!cases[k]) return;
    $$('#caseBar button').forEach((n) => n.classList.toggle('on', n.dataset.v === k));
    cases[k].forEach((v, i) => {
      $('#proposal-' + i).value = v;
    });
    refreshProposals();
  }
  function unify(key, index) {
    const g = proposalState.conflicts.find((t) => t.key === key);
    if (!g) return;
    proposals.forEach((o, i) => {
      if (o.key === key) $('#proposal-' + i).value = g.values[Number(index)];
    });
    refreshProposals();
  }
  function acceptProposals() {
    refreshProposals();
    if (!proposalState.ok) return;
    const changed = commitChange(() => proposalState.doc, 'توحيد قيم الحقول');
    closeDialog();
    renderAll();
    closeRails();
    toast(changed ? 'اعتُمدت القيم في كل مواضعها.' : 'لم تتغيّر القيم.');
  }
  function historyRow(r, head, prior, approval) {
    const list = C.difference(prior?.doc, r.doc);
    const title = prior
      ? list.slice(0, 3).join('، ') + (list.length > 3 ? ' …' : '')
      : r.rev === 1
        ? 'أول مراجعة'
        : 'أقدم مراجعة محفوظة';
    const appBadge = approval ? `<span class="badge-soft">معتمدة داخليًا</span>` : '';
    return `<button class="rowitem" data-act="seeRevision" data-v="${r.rev}">${ic('doc', 19)}<span class="itemText"><b>المراجعة ${r.rev} · ${esc(r.why)}</b><small>${esc(stamp(r.time))} — ${esc(title)}</small></span>${appBadge}${head ? '<span class="current">الحالية</span>' : ''}${ic('next', 16)}</button>`;
  }
  async function historyDialog(mode = 'saved') {
    const alreadyOpen = modal.open;
    const r = await session.verified();
    if (alreadyOpen && !modal.open) return;
    const receipts = mode === 'receipts';
    const apps = r.approvals || [];
    const head = `<div class="subtab"><button class="${receipts ? '' : 'on'}" data-act="history">المراجعات (${r.history.length})</button><button class="${receipts ? 'on' : ''}" data-act="receipts">طلبات الإخراج (${r.events.length})</button></div>`;
    const body = receipts
      ? `<p class="explain">آخر 60 طلب إخراج محلي. السجل يثبت طلب الإخراج لمراجعة، ولا يثبت حفظ ملف على القرص أو نجاح الطباعة.</p><div class="stack">${r.events.map((e) => `<div class="rowitem">${ic(e.type === 'docx' ? 'doc' : 'print')}<span class="itemText"><b>${e.type === 'docx' ? 'مستند Word' : 'طباعة / PDF'}${e.layoutVersion ? ' · ' + esc(e.layoutVersion) : ''}</b><small>${esc(stamp(e.time))}${e.sha256 ? ' · بصمة ' + esc(e.sha256.slice(0, 12)) + '…' : ''}</small></span><span class="current">المراجعة ${e.rev}</span></div>`).join('') || '<div class="no-outputs">لا توجد طلبات إخراج بعد.</div>'}</div>`
      : `<p class="explain">آخر 30 مراجعة في ${store.persistent ? 'قاعدة المتصفح المحلية' : 'الذاكرة المؤقتة'}. اختر مراجعة لمعاينتها أو اعتمادها داخليًا. الاستعادة أو أي تعديل لاحق ينشئ مراجعة جديدة ولا يغيّر المراجعات المثبتة.</p><div class="stack">${r.history
          .map((x, i) => historyRow(x, x.rev === r.rev, r.history[i - 1], apps.find((a) => a.rev === x.rev)))
          .reverse()
          .join('')}</div>`;
    modalOpen({
      title: 'سجل المستند',
      size: 'wide',
      icon: 'clock',
      body: head + body,
      foot: btn('close', 'إغلاق'),
    });
  }
  function revisionDialog(rev) {
    const r = session.record.history.find((x) => x.rev === Number(rev));
    if (!r) throw new Error('المراجعة غير موجودة.');
    chosenRevision = r.rev;
    const approval = docApprovals().find((a) => a.rev === r.rev);
    const changes = C.difference(r.doc, doc());
    const old = r.rev !== session.record.rev;
    const notice =
      (approval
        ? `<div class="notice">معتمدة داخليًا للمراجعة من طرف <b>${esc(approval.reviewer)}</b> بتاريخ ${esc(stamp(approval.at))}${approval.note ? ' — ' + esc(approval.note) : ''}. (اعتماد مراجعة محلي لا يمثل توقيعًا رسميًا؛ وأي تعديل لاحق يفتح مراجعة جديدة).</div>`
        : '') +
      (old
        ? `<div class="blocked-note">الاختلاف عن الحالة الحالية: ${esc(changes.join('، ') || 'المحتوى متطابق.')}</div>`
        : '');
    modalOpen({
      title: 'المراجعة ' + r.rev + ' · ' + stamp(r.time),
      icon: 'clock',
      size: 'previewDlg',
      body: notice + `<article class="paper">${S.paperHTML(C.render(r.doc), { rev: r.rev })}</article>`,
      foot:
        (!approval ? btn('approvePrompt', 'اعتماد داخلي للمراجعة', 'checkCircle', 'primary') : '') +
        (old && changes.length ? btn('restoreRevision', 'استعادة كمراجعة جديدة', 'clock') : '') +
        btn('history', 'عودة للسجل', 'prev'),
    });
  }
  async function restore() {
    const rev = chosenRevision;
    await session.verified();
    const saved = session.record.history.find((x) => x.rev === rev);
    if (!saved) throw new Error('المراجعة غير موجودة.');
    const changed = commitChange(() => C.clone(saved.doc), 'استعادة المراجعة ' + rev);
    closeDialog();
    renderAll();
    closeRails();
    const current = await session.flush();
    toast(changed ? 'استُعيدت المراجعة ' + rev + ' في المراجعة ' + current.rev : 'لا اختلاف في المحتوى.');
  }
  function conflictDialog() {
    modalOpen({
      title: 'توجد مراجعة أحدث',
      icon: 'warn',
      body: `<p class="explain">تغيّرت هذه المسودة في نافذة أخرى. توقّف الحفظ ولم تُستبدل المراجعة الأحدث. يمكنك حفظ عمل هذه النافذة كمستند مستقل أو تحميل آخر حالة محفوظة.</p><div class="notice warm">تحميل الأحدث سيتخلّى عن تغييرات هذه النافذة فقط. يمكنك تنزيل مشروعك بصيغة JSON أولًا.</div>`,
      foot:
        btn('fork', 'حفظ في نسخة مستقلة', 'copy', 'primary') +
        btn('reloadLatest', 'تحميل الأحدث', 'clock') +
        btn('backup', 'مشروع JSON', 'download', 'ghost'),
    });
  }
  async function fork() {
    const d = C.clone(doc());
    d.title = d.title.slice(0, 112) + ' — نسخة محلية';
    d.ref = d.ref.slice(0, 48) + '-COPY';
    await session.start(d, 'نسخة من تعارض محلي');
    resetView();
    toast('حُفظت نسختك في مستند مستقل.');
  }
  async function reloadLatest() {
    const latest = await store.load(session.record.id);
    if (!latest) throw new Error('تعذّر العثور على المستند.');
    session.open(latest);
    resetView();
    toast('حُمّلت المراجعة ' + latest.rev);
  }
  function localNote() {
    return store.persistent
      ? 'يعمل البرنامج كتطبيق سطح مكتب محلي مستقل دون أي خدمات مزامنة أو اتصال شبكي. الحفظ محلي على هذا الجهاز فقط.'
      : 'هذه بيئة عرض مؤقتة. نزّل ملف المحرّر وافتحه محليًا على جهازك لتفعيل التخزين الدائم دون اتصال.';
  }
  async function filesDialog() {
    await session.flush();
    const rows = await store.all();
    modalOpen({
      title: 'مستنداتي',
      icon: 'folder',
      size: 'wide',
      body: `<p class="explain">${localNote()} استورد ملف مشروع مَتْن لإضافة نسخة جديدة دون استبدال المسودات.</p><div class="stack">${rows.map((x) => `<button class="rowitem" data-act="openFile" data-v="${esc(x.id)}"><span class="badgeIcon">${ic('doc', 19)}</span><span class="itemText"><b>${esc(x.doc.title || 'بلا عنوان')}</b><small><bdi>${esc(x.doc.ref)}</bdi> · المراجعة ${x.rev} · ${esc(stamp(x.time))}</small></span>${x.id === session.record.id ? '<span class="current">الحالي</span>' : ''}${ic('next', 16)}</button>`).join('')}</div>`,
      foot:
        btn('new', 'مستند جديد', 'plus', 'primary') +
        btn('import', 'استيراد مشروع', 'upload') +
        btn('help', 'الدليل', 'help', 'ghost'),
    });
  }
  async function openFile(key) {
    await session.flush();
    const r = await store.load(key);
    if (!r) throw new Error('الملف غير موجود.');
    session.open(r);
    resetView();
  }
  function tplCard(icon, label, text, k) {
    return `<button class="tpl" data-act="useTemplate" data-v="${k}"><span class="badgeIcon">${ic(icon, 21)}</span><span><strong>${esc(label)}</strong><small>${esc(text)}</small></span></button>`;
  }
  async function newDialog() {
    if (!advanceRevision()) return;
    await session.flush();
    templateChoices = await store.templates();
    const basic =
      tplCard('house', 'بيع عقار', 'ستة بنود وحقول فارغة لبيانات البيع.', 'sale') +
      tplCard('doc', 'إيجار سكني', 'خمسة بنود للعين والمدة والأجرة.', 'rent') +
      tplCard('coins', 'إقرار بدين', 'أربعة بنود للأطراف والمبلغ والأجل.', 'debt') +
      tplCard('pen', 'مستند فارغ', 'ابدأ ببند واحد أو الصق المصدر النصّي.', 'blank');
    const sample =
      tplCard('link', 'تجربة التكرار', 'اختبر القيم المتعارضة بالحالات A وB وC.', 'lab') +
      tplCard('scales', 'مثال بيع مكتمل', 'مستند جديد ببيانات تجريبية جاهزة.', 'sample');
    modalOpen({
      title: 'مستند جديد',
      icon: 'plus',
      size: 'wide',
      body:
        `<p class="explain">اختر بداية لمسودة مستقلة. هذه نماذج تدريبية لا صيغ رسمية، ولا تستعمل معها بيانات حقيقية.</p><div class="cardgrid">${basic}</div><h3 class="sub">للتجربة</h3><div class="cardgrid">${sample}</div>` +
        (templateChoices.length
          ? '<h3 class="sub">قوالبي المحلية بإصداراتها</h3><div class="cardgrid">' +
            templateChoices
              .map((t, i) =>
                tplCard(
                  'grid',
                  `${t.title} (إصدار ${t.version || 1})`,
                  `${t.doc.sections.length} بنود · ${t.doc.fields.length} حقول`,
                  'own' + i,
                ),
              )
              .join('') +
            '</div>'
          : ''),
      foot: btn('import', 'استيراد مشروع JSON', 'upload') + cancel(),
    });
  }
  async function startFrom(k) {
    if (switches) return;
    switches++;
    try {
      const rows = await store.all();
      let i = rows.length + 1;
      const year = C.day().slice(0, 4);
      let ref;
      do {
        ref = `MTN-${year}-${String(i++).padStart(3, '0')}`;
      } while (rows.some((r) => r.doc.ref === ref));
      let d;
      let initialMeta = null;
      if (k.startsWith('own')) {
        const chosenTpl = templateChoices[Number(k.slice(3))];
        d = C.clone(chosenTpl.doc);
        initialMeta = {
          templateMeta: {
            templateId: chosenTpl.id,
            familyId: chosenTpl.familyId || chosenTpl.id,
            version: chosenTpl.version || 1,
            title: chosenTpl.title,
          },
        };
      } else if (k === 'sample') d = T.sale();
      else if (k === 'sale') d = C.freshTemplate(T.sale());
      else if (['lab', 'debt', 'blank', 'rent'].includes(k)) d = T[k]();
      else throw new Error('قالب غير معروف');
      d.ref = ref;
      await session.start(d, 'إنشاء المستند', initialMeta);
      resetView();
      if (k === 'lab') proposalDialog();
      else if (k === 'blank') gotoSection(activeId, 'title');
      else toast('أُنشئت مسوّدة مستقلة.');
    } finally {
      switches--;
    }
  }
  async function templateDialog() {
    templateChoices = await store.templates();
    const families = [...new Map(templateChoices.map((t) => [t.familyId || t.id, t])).values()];
    const curFamily = session.record?.meta?.templateMeta?.familyId || '';
    const familyOptions =
      `<option value="">إنشاء قالب مستقل جديد (إصدار 1)</option>` +
      families
        .map(
          (f) =>
            `<option value="${esc(f.familyId || f.id)}"${(f.familyId || f.id) === curFamily ? ' selected' : ''}>إصدار جديد من «${esc(f.title)}» (التالي v${(Number(f.version) || 1) + 1})</option>`,
        )
        .join('');
    modalOpen({
      title: 'حفظ كقالب محلي بإصدار',
      icon: 'grid',
      body:
        input('templateName', 'اسم القالب', doc().title, { max: 120 }) +
        `<label class="formlabel">مسار الإصدار<select id="templateFamily">${familyOptions}</select></label>` +
        '<div class="notice warm">حفظ إصدار جديد من قالب قائم لا يغيّر أي مسودة قديمة أُنشئت من إصدار سابق. تُفرّغ قيم الحقول والمرجع فقط وتبقى الصياغة الثابتة كما هي.</div>',
      initial: '#templateName',
      foot: btn('doTemplate', 'حفظ إصدار القالب', 'save', 'primary') + cancel(),
    });
  }
  async function saveTemplate() {
    const name = C.label($('#templateName').value);
    const familyId = $('#templateFamily')?.value || '';
    if (!name) throw new Error('اختر اسمًا للقالب.');
    await session.verified();
    const saved = await store.saveTemplateVersion(name, doc(), familyId);
    closeDialog();
    toast(`حُفظ القالب «${saved.title}» (الإصدار ${saved.version}) تحت «مستند جديد».`);
  }
  async function importFile(file) {
    if (!file) return;
    try {
      if (file.size > 2200000) throw new Error('حجم ملف المشروع كبير. الحدّ 2.2 ميغابايت.');
      const d = C.importProject(await file.text());
      await session.flush();
      await session.start(d, 'استيراد مشروع');
      resetView();
      toast('فتحنا المشروع كمسودة جديدة.');
    } catch (e) {
      if (e instanceof SyntaxError) dialogError('المحتوى ليس ملف JSON صالحًا.');
      else failure(e);
    }
  }
  function backup() {
    const obj = C.project(doc());
    saveAs(JSON.stringify(obj, null, 2), 'application/json;charset=utf-8', currentName('matn.json'));
    toast(
      store.persistent
        ? 'طُلب تنزيل مشروع قابل للتحرير، بلا سجل المراجعات.'
        : 'إذا منع العارض التنزيل، افتح المحرّر في متصفح مستقل.',
      !store.persistent,
    );
  }
  function exportMenu(b) {
    menu(
      b,
      [
        'إخراج المسودة',
        item('word', 'مستند Word', 'doc', '', 'DOCX'),
        item('print', 'طباعة أو حفظ PDF', 'print', '', 'A4'),
        null,
        item('backup', 'مشروع قابل للتحرير', 'download', '', 'JSON'),
        item('receipts', 'سجلّ طلبات الإخراج', 'clock'),
      ],
      true,
    );
  }
  async function previewDialog() {
    const r = await session.verified();
    const bundle = effectiveBundle(r.doc, r);
    const a = bundle.assess;
    const pinnedRecord = { ...r, doc: bundle.doc };
    previewPin = a.ready ? C.snap(pinnedRecord, r.rev, MatnDocx.layoutVersion) : null;
    const tmp = a.ready ? previewPin.view : C.render(bundle.doc);
    const hiddenNote = bundle.hiddenIds.size
      ? `<div class="notice">أُخفي ${bundle.hiddenIds.size} بند/بنود مؤقتًا وفق شروط الظهور المحددة.</div>`
      : '';
    const note = !a.ready
      ? `<div class="blocked-note">معاينة فقط. توجد ${a.errors.length} أخطاء تمنع الإخراج. أولها: ${esc(a.errors[0].message)}.</div>`
      : !store.persistent
        ? '<div class="blocked-note">هذا العرض مؤقت. للتنزيل والطباعة افتح ملف المحرّر في نافذة متصفح مستقلة.</div>'
        : '';
    const controls = !a.ready
      ? btn('openAudit', 'معالجة الأخطاء', 'listCheck', 'primary')
      : btn('previewWord', 'تنزيل Word', 'download', 'primary') +
        btn('previewPrint', 'طباعة / PDF', 'print');
    modalOpen({
      title: 'معاينة المراجعة ' + r.rev,
      icon: 'eye',
      size: 'previewDlg',
      body: hiddenNote + note + `<article class="paper" id="previewPaper">${S.paperHTML(tmp, { rev: r.rev })}</article>`,
      foot:
        controls +
        btn('close', 'عودة للتحرير') +
        (a.ready
          ? `<span class="labelnote">${ic('checkCircle', 16)}التخطيط ${esc(MatnDocx.layoutVersion)} · يتطابق المحتوى.</span>`
          : ''),
    });
  }
  async function output(type, fromPreview = false) {
    const r = await session.verified();
    const bundle = effectiveBundle(r.doc, r);
    if (!bundle.assess.ready) {
      closeDialog();
      tabs(true);
      toast('صحّح الأخطاء المانعة في لوحة التدقيق.', true);
      return;
    }
    const pinnedRecord = { ...r, doc: bundle.doc };
    const pin = fromPreview ? previewPin : C.snap(pinnedRecord, r.rev, MatnDocx.layoutVersion);
    if (!pin || pin.id !== r.id || pin.revision !== r.rev)
      throw new Error('تغيّرت المراجعة، أعد فتح المعاينة.');
    // Generate before the receipt; record dispatch request + deterministic SHA-256 fingerprint.
    const bytes = type === 'docx' ? MatnDocx.make(pin) : null;
    const sha256 = bytes ? await sha256Hex(bytes) : '';
    const name = currentName('docx', pin.revision);
    await session.receipt(pin, type, sha256);
    if (type === 'docx') {
      saveAs(bytes, MatnDocx.mime, name);
      toast(
        store.persistent
          ? 'طُلب تنزيل Word للمراجعة ' + pin.revision
          : 'قد يحظر العارض التنزيل. افتح المحرّر في متصفح مستقل.',
        !store.persistent,
      );
    } else {
      closeDialog();
      closeRails();
      $('#printRoot').innerHTML =
        `<article class="paper">${S.paperHTML(pin.view, { rev: pin.revision })}</article>`;
      if (document.fonts) await document.fonts.ready;
      window.print();
    }
  }
  function approvePrompt() {
    modalOpen({
      title: `اعتماد داخلي للمراجعة ${chosenRevision}`,
      icon: 'checkCircle',
      size: 'narrow',
      initial: '#revApprover',
      body:
        input('revApprover', 'اسم المراجع الداخلي', 'مراجع المكتب', { max: 80 }) +
        input('revNote', 'ملاحظة المراجعة (اختياري)', '', { max: 120 }) +
        '<div class="notice warm">تُجمَّد هذه المراجعة داخليًا وتُفتح مراجعة جديدة عند أي تعديل لاحق. هذا الإجراء تنظيمي محلي ولا يمثّل توقيعًا إلكترونيًا أو توثيقًا رسميًا.</div>',
      foot: btn('doApprove', 'تثبيت الاعتماد الداخلي', 'checkCircle', 'primary') + btn('seeRevision', 'إلغاء', '', 'outline', String(chosenRevision)),
    });
  }
  async function doApprove() {
    const who = C.label($('#revApprover')?.value || '');
    const note = C.label($('#revNote')?.value || '');
    if (!who) throw new Error('أدخل اسم المراجع أولًا.');
    await session.approve(chosenRevision, who, note);
    toast(`ثُبّت الاعتماد الداخلي للمراجعة ${chosenRevision}.`);
    revisionDialog(chosenRevision);
  }
  function sectionRuleDialog(sid) {
    const s = findSection(sid);
    if (!s) return;
    const cur = docRules()[sid] || {};
    const fieldOpts = doc().fields
      .map((f) => `<option value="${esc(f.id)}"${cur.fieldId === f.id ? ' selected' : ''}>${esc(f.label)}</option>`)
      .join('');
    const ops = [
      ['', 'ظاهر دائمًا (بلا شرط)'],
      ['filled', 'يظهر إذا كان الحقل مستوفى (غير فارغ)'],
      ['empty', 'يظهر إذا كان الحقل فارغًا'],
      ['eq', 'يظهر إذا ساوت قيمة الحقل:'],
      ['neq', 'يظهر إذا اختلفت قيمة الحقل عن:'],
      ['gt', 'يظهر إذا زادت القيمة الرقمية عن:'],
      ['lt', 'يظهر إذا قلّت القيمة الرقمية عن:'],
    ];
    modalOpen({
      title: `شرط ظهور «${s.title || sid}»`,
      icon: 'settings',
      body:
        `<label class="formlabel">نوع الشرط<select id="ruleOp">${ops.map(([k, l]) => `<option value="${k}"${(cur.op || '') === k ? ' selected' : ''}>${l}</option>`).join('')}</select></label>` +
        `<label class="formlabel">الحقل المرتبط<select id="ruleField">${fieldOpts}</select></label>` +
        input('ruleVal', 'القيمة المقارَنة (عند الحاجة)', cur.value || '', { max: 120, dir: 'auto' }) +
        '<p class="tiny">عند إخفاء بند مشروط تُحدّث أرقام الإحالات التلقائية عند المعاينة والتصدير.</p>',
      foot: btn('saveSectionRule', 'حفظ الشرط', 'check', 'primary', sid) + cancel(),
    });
  }
  async function saveSectionRule(sid) {
    const op = $('#ruleOp')?.value || '';
    const fieldId = $('#ruleField')?.value || '';
    const value = C.norm($('#ruleVal')?.value || '');
    await session.updateMeta((meta) => {
      const next = { ...(meta.sectionRules || {}) };
      if (!op || !fieldId) delete next[sid];
      else next[sid] = { fieldId, op, value };
      return { ...meta, sectionRules: next };
    });
    closeDialog();
    renderAll();
    toast(op ? 'حُفظ شرط ظهور البند.' : 'أُزيل شرط الظهور.');
  }
  async function partiesDialog() {
    const list = await store.parties();
    const roles = docPartyRoles();
    const roleEntries = Object.entries(roles);
    const sameNameCounts = new Map();
    for (const p of list) {
      const k = C.label(p.name);
      sameNameCounts.set(k, (sameNameCounts.get(k) || 0) + 1);
    }
    const partyCards = list
      .map((p) => {
        const dup = (sameNameCounts.get(C.label(p.name)) || 0) > 1;
        const kindLabel = p.kind === 'group' ? 'تعدّد' : p.kind === 'entity' ? 'شخص معنوي' : 'فرد';
        return `<div class="party-card"><div class="party-head"><div><b>${esc(p.name)}</b> <span class="badge-soft">${kindLabel} · إصدار ${p.version}</span>${dup ? ' <span class="badge-warn">اسم متطابق — معرّف مستقل</span>' : ''}</div><span class="tiny" dir="ltr">${esc(p.id.slice(0, 12))}</span></div><p class="tiny">${esc(P.formatSummary(p))}</p><div class="inline" style="margin-top:8px;gap:6px;flex-wrap:wrap">${btn('bindPartyPrompt', 'ربط بحقل في المسودة', 'link', 'small primary', p.id)}${btn('editParty', 'تعديل', 'pen', 'small outline', p.id)}${btn('deleteParty', 'حذف', 'trash', 'small redText', p.id)}</div></div>`;
      })
      .join('');
    const boundRows = roleEntries
      .map(([fid, rb]) => {
        const cur = list.find((x) => x.id === rb.partyId);
        const stale = P.isStaleRole(rb, cur);
        const f = findField(fid);
        return `<div class="party-card"><div class="party-head"><b>${esc(f?.label || fid)}</b><span class="${stale ? 'badge-warn' : 'badge-soft'}">${stale ? `لقطة v${rb.partyVersion} (السجل v${cur.version})` : `لقطة مثبّتة v${rb.partyVersion}`}</span></div><p class="tiny">${esc(rb.displayValue)}</p>${stale ? `<div style="margin-top:6px">${btn('refreshPartyRole', 'تحديث اللقطة من السجل', 'swap', 'small outline', fid)}</div>` : ''}</div>`;
      })
      .join('');
    modalOpen({
      title: 'سجل الأطراف والتمثيل المحلي',
      icon: 'users',
      size: 'wide',
      body:
        '<p class="explain">تُربط الأطراف بالمسودة عبر لقطة غير قابلة للتغيير (PartyRole Snapshot). تعديل شخص في السجل يرفع إصداره ولا يغيّر العقود أو المسودات السابقة، ولا تُدمج الشخصيات متطابقة الأسماء.</p>' +
        (boundRows ? '<h3 class="sub">الأطراف المثبّتة في هذه المسودة</h3>' + boundRows : '') +
        '<h3 class="sub">السجل المحلي للأطراف</h3>' +
        (partyCards || '<div class="zero-state">لا توجد أطراف محفوظة بعد. أضف فردًا أو حالة تعدّد أو تمثيل ببيانات اصطناعية.</div>'),
      foot: btn('newParty', 'إضافة طرف للسجل', 'plus', 'primary') + cancel(),
    });
  }
  async function partyFormDialog(pid = '') {
    editingPartyId = pid;
    const list = pid ? await store.parties() : [];
    const cur = list.find((x) => x.id === pid);
    const membersText = (cur?.members || []).map((m) => [m.name, m.identifier, m.share].filter(Boolean).join(' | ')).join('\n');
    modalOpen({
      title: cur ? `تعديل الطرف (إصدار ${cur.version} ← ${cur.version + 1})` : 'إضافة طرف محلي جديد',
      icon: 'users',
      initial: '#pName',
      body:
        `<label class="formlabel">نوع الطرف<select id="pKind"><option value="individual"${cur?.kind === 'individual' ? ' selected' : ''}>فرد</option><option value="group"${cur?.kind === 'group' ? ' selected' : ''}>تعدّد (شريكان أو أكثر)</option><option value="entity"${cur?.kind === 'entity' ? ' selected' : ''}>جهة / تمثيل قانوني</option></select></label>` +
        input('pName', 'الاسم الكامل / اسم الجهة', cur?.name || '', { max: 120, ph: 'بيانات اصطناعية فقط' }) +
        `<div class="pair">` +
        input('pIdent', 'معرّف/مرجع تنظيمي (اختياري)', cur?.identifier || '', { max: 60, dir: 'auto' }) +
        input('pCap', 'الصفة الافتراضية', cur?.capacity || '', { max: 60, ph: 'مثال: بائع، وكيل، مؤجر' }) +
        `</div>` +
        `<label class="formlabel">أعضاء التعدّد (سطر لكل شريك عند اختيار «تعدّد»: الاسم | المعرّف | الحصة)<textarea id="pMembers" rows="3">${esc(membersText)}</textarea></label>` +
        `<div class="pair">` +
        input('pRepName', 'اسم الممثّل/الوكيل (عند التمثيل)', cur?.representative?.name || '', { max: 90 }) +
        input('pRepRole', 'صفة الممثّل', cur?.representative?.role || '', { max: 60, ph: 'مثال: وكيل، مسيّر' }) +
        `</div>` +
        input('pRepBasis', 'سند التمثيل', cur?.representative?.basis || '', { max: 120, ph: 'مثال: وكالة رقم 14/2026' }),
      foot: btn('savePartyForm', cur ? 'حفظ إصدار جديد' : 'حفظ في السجل', 'check', 'primary') + btn('parties', 'رجوع للسجل', 'prev'),
    });
  }
  async function savePartyForm() {
    const kind = $('#pKind')?.value || 'individual';
    const name = $('#pName')?.value || '';
    const identifier = $('#pIdent')?.value || '';
    const capacity = $('#pCap')?.value || '';
    const rawMembers = ($('#pMembers')?.value || '')
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)
      .map((line) => {
        const [n, id, share] = line.split('|').map((x) => x.trim());
        return { name: n, identifier: id || '', share: share || '' };
      });
    const repName = C.label($('#pRepName')?.value || '');
    const repRole = C.label($('#pRepRole')?.value || '');
    const repBasis = C.label($('#pRepBasis')?.value || '');
    const payload = {
      kind,
      name,
      identifier,
      capacity,
      members: rawMembers,
      representative: repName ? { name: repName, role: repRole || 'ممثّل', basis: repBasis } : null,
    };
    const existing = editingPartyId ? (await store.parties()).find((x) => x.id === editingPartyId) : null;
    const saved = existing ? P.updateParty(existing, payload) : P.createParty(payload);
    await store.saveParty(saved);
    toast(existing ? `حُفظ الإصدار ${saved.version} من الطرف دون تعديل العقود السابقة.` : 'أُضيف الطرف إلى السجل المحلي.');
    await partiesDialog();
  }
  async function bindPartyPrompt(pid) {
    const list = await store.parties();
    const party = list.find((x) => x.id === pid);
    if (!party) throw new Error('الطرف غير موجود');
    const candidates = doc().fields.filter((f) => f.kind === 'person' || f.kind === 'text');
    if (!candidates.length) throw new Error('لا توجد حقول نصية أو حقول أشخاص في هذه المسودة.');
    modalOpen({
      title: `ربط «${party.name}» بحقل`,
      icon: 'link',
      size: 'narrow',
      body:
        `<label class="formlabel">الحقل المستهدف<select id="bindTargetField">${candidates.map((f) => `<option value="${esc(f.id)}">${esc(f.label)}</option>`).join('')}</select></label>` +
        `<div class="notice">سيُكتب الملخّص في الحقل وتُحفظ لقطة مجمدة بالإصدار ${party.version}.</div>`,
      foot: btn('doBindParty', 'ربط وتثبيت اللقطة', 'check', 'primary', pid) + btn('parties', 'إلغاء', 'prev'),
    });
  }
  async function doBindParty(pid) {
    const fieldId = $('#bindTargetField')?.value || '';
    const party = (await store.parties()).find((x) => x.id === pid);
    if (!party || !fieldId) return;
    const role = P.bindRole(party, fieldId);
    commitChange((d) => {
      const target = d.fields.find((f) => f.id === fieldId);
      if (target) target.value = role.displayValue;
    }, 'ربط طرف بلقطة مجمدة');
    await session.updateMeta((meta) => ({
      ...meta,
      partyRoles: { ...(meta.partyRoles || {}), [fieldId]: role },
    }));
    renderAll();
    toast(`ثُبّتت لقطة «${party.name}» (v${party.version}) في الحقل.`);
    await partiesDialog();
  }
  async function refreshPartyRole(fid) {
    const role = docPartyRoles()[fid];
    if (!role) return;
    const latest = (await store.parties()).find((x) => x.id === role.partyId);
    if (!latest) throw new Error('الطرف محذوف من السجل؛ احتفظ باللقطة المجمدة.');
    const nextRole = P.bindRole(latest, fid, role.roleLabel);
    commitChange((d) => {
      const f = d.fields.find((x) => x.id === fid);
      if (f) f.value = nextRole.displayValue;
    }, 'تحديث لقطة الطرف من السجل');
    await session.updateMeta((meta) => ({
      ...meta,
      partyRoles: { ...(meta.partyRoles || {}), [fid]: nextRole },
    }));
    renderAll();
    toast(`حُدّثت اللقطة إلى الإصدار ${latest.version}.`);
    await partiesDialog();
  }
  async function handleDocxImport(file) {
    if (!file) return;
    try {
      if (file.size > 5000000) throw new Error('حجم ملف Word يتجاوز حد الاستيراد التجريبي (5 ميغابايت).');
      const buf = new Uint8Array(await file.arrayBuffer());
      const parsed = await DI.parseDocx(buf);
      const report = DI.diffAgainstDoc(doc(), parsed);
      pendingDocxDiff = report;
      const warnHtml = report.warnings.length
        ? report.warnings.map((w) => `<div class="blocked-note">${esc(w.message)}</div>`).join('')
        : '<div class="notice">لم تُكتشف عناصر غير مدعومة (جداول أو حواشٍ أو رسومات) في ملف Word.</div>';
      const statusAr = { unchanged: 'مطابق', modified: 'معدّل', added: 'مضاف', removed: 'محذوف' };
      const diffHtml = report.diffs
        .map(
          (d) =>
            `<div class="diff-box ${d.status}"><div class="diff-meta"><b>${esc(d.title)}</b><span>${statusAr[d.status]}${d.preservedFields.length ? ` · حُفظ ${d.preservedFields.length} رابط حقل` : ''}${d.lostFields.length ? ` · ⚠ فقدان محتمل لـ ${d.lostFields.length} حقل` : ''}</span></div>${d.status !== 'removed' ? `<p class="tiny lineitem">${esc(d.newText.slice(0, 220))}${d.newText.length > 220 ? '…' : ''}</p>` : '<p class="tiny">سيُحذف هذا البند إن اعتمدت الفروق.</p>'}</div>`,
        )
        .join('');
      modalOpen({
        title: 'مراجعة فروق استيراد Word',
        icon: 'upload',
        size: 'wide',
        body:
          `<p class="explain">تتم مقارنة فقرات ملف Word ببنود المسودة الحالية مع محاولة استعادة روابط الحقول تلقائيًا. لن يتغيّر المستند قبل موافقتك الصريحة.</p>` +
          warnHtml +
          `<div class="stack">${diffHtml}</div>`,
        foot:
          (report.changedCount ? btn('acceptDocxDiff', 'اعتماد الفروق على المسودة', 'check', 'primary') : '') +
          cancel(),
      });
    } catch (e) {
      failure(e);
    }
  }
  function acceptDocxDiff() {
    if (!pendingDocxDiff) return;
    const nextDoc = DI.applyImportDiff(doc(), pendingDocxDiff);
    pendingDocxDiff = null;
    commitChange(() => nextDoc, 'استيراد فروق من Word');
    closeDialog();
    renderAll();
    closeRails();
    toast('طُبّقت الفروق المعتمدة مع الحفاظ على روابط الحقول المستعادة.');
  }
  function helpDialog() {
    const body = `<div class="guide"><div class="notice ${store.persistent ? '' : 'warm'}">${localNote()} نموذج هندسي تجريبي. لا تُدخل معلومات شخصية أو وثائق عملاء. لا ينتج عقودًا معتمدة أو صالحة للتوقيع.</div>
 <div><h3>تحرير النص والحقول والإحالات</h3><p>اضغط عنوان المستند لتغيير العنوان والمرجع. حرّر عنوان أي بند أو فقرته مباشرة. اضغط قيمة ملوّنة لتعديلها مرة واحدة في جميع المواضع. من قائمة «إدراج حقل» يمكنك إدراج متغيّر أو إحالة ديناميكية إلى بند تتحدّث تلقائيًا عند الترتيب أو الشروط.</p></div>
 <div><h3>سجل الأطراف، الشروط والإصدارات</h3><p>يتيح «سجل الأطراف» حفظ بيانات الأفراد والتعدّد والتمثيل وربطها بلقطات مجمدة لا تتأثر بتعديل السجل لاحقًا. يمكن ضبط «شرط ظهور البند» من قائمة نقاط البند، وحفظ إصدارات متتالية للقوالب، وتثبيت اعتماد مراجعة داخلي محلي للمراجعة دون ادعاء توقيع رسمي.</p></div>
 <div><h3>جرّب التعارض واستيراد Word</h3><p>اختر «مستند جديد» ← «تجربة التكرار». طبّق A ثم جرّب B وC. كما يتيح «استيراد Word» فحص ملف DOCX وعرض تحذيرات العناصر غير المدعومة ومراجعة الفروق قبل الاعتماد.</p></div>
 <div><h3>الحفظ والإخراج</h3><p>يبدأ الحفظ المحلي بعد هدوء الكتابة بنحو 0.8 ثانية على هذا الجهاز فقط دون أي مزامنة شبكية. تعرض الساعة آخر 30 مراجعة و60 طلب إخراج مع بصمة SHA-256 وإصدار التخطيط.</p></div>
 <div><h3>اختصارات</h3><p><code>Ctrl+S</code> حفظ محلي · <code>Ctrl+Z</code> تراجع · <code>Ctrl+Y</code> إعادة · <code>Ctrl+B</code> عريض للتحديد · <code>Ctrl+P</code> طباعة. استعمل ⌘ على ماك.</p></div>
 <p class="tiny">مَتْن · نسخة سطح مكتب محلية 0.1 · الخطوط: IBM Plex Sans Arabic وAmiri برخصة SIL OFL 1.1.</p></div>`;
    modalOpen({
      title: 'دليل مَتْن',
      icon: 'help',
      size: 'wide',
      body,
      foot: btn('close', 'عودة للمحرّر', 'check', 'primary') + btn('new', 'مستند جديد', 'plus'),
    });
  }
  const actions = {
    close: closeDialog,
    closeRails,
    outline: () => showRail('outline'),
    fields: () => tabs(false),
    issues: () => tabs(true),
    help: helpDialog,
    openAudit: () => {
      closeDialog();
      tabs(true);
    },
    resetSearch: () => {
      $('#fieldSearch').value = '';
      fields();
    },
    save: manualSave,
    files: filesDialog,
    openFile,
    new: newDialog,
    useTemplate: startFrom,
    import: () => {
      $('#import').value = '';
      $('#import').click();
    },
    importDocx: () => {
      $('#importDocxInput').value = '';
      $('#importDocxInput').click();
    },
    acceptDocxDiff,
    parties: partiesDialog,
    newParty: () => partyFormDialog(),
    editParty: (id) => partyFormDialog(id),
    savePartyForm,
    deleteParty: async (id) => {
      await store.deleteParty(id);
      toast('أُزيل الطرف من السجل المحلي (بقيت لقطات العقود السابقة محفوظة).');
      await partiesDialog();
    },
    bindPartyPrompt,
    doBindParty,
    refreshPartyRole,
    meta: metaDialog,
    saveMeta,
    history: () => historyDialog(),
    receipts: () => historyDialog('receipts'),
    seeRevision: revisionDialog,
    approvePrompt,
    doApprove,
    restoreRevision: restore,
    fork,
    reloadLatest,
    source: sourceDialog,
    saveSource,
    saveTemplate: templateDialog,
    doTemplate: saveTemplate,
    resolve: proposalDialog,
    case: chooseCase,
    unify: (id, b) => unify(id, b.dataset.choice),
    applyProposals: acceptProposals,
    insertExisting: () => {
      closeDialog();
      closeRails();
      insertMenu($('[data-act="insert"]'));
    },
    goto: (id) => gotoSection(id),
    titleFocus: (id) => gotoSection(id, 'title'),
    fixSection: (id) => gotoSection(id, C.norm(findSection(id)?.title) ? 'text' : 'title'),
    sectionMenu: (id, b) => sectionMenu(b, id),
    sectionRule: sectionRuleDialog,
    saveSectionRule,
    moveUp: (id) => moveSection(id, doc().sections.findIndex((x) => x.id === id) - 1),
    moveDown: (id) => moveSection(id, doc().sections.findIndex((x) => x.id === id) + 1),
    addSection: () => addSection(),
    addAfter: addSection,
    doAdd,
    copySection,
    deleteSection: confirmDelete,
    doDel: deleteSection,
    align: (_, b) =>
      menu(
        b,
        Object.entries(alignNames).map(([k, v]) =>
          item('setAlignment', v, k, k, findSection(activeId).align === k ? 'الحالي' : ''),
        ),
      ),
    setAlignment: (k) => {
      commitChange((d) => {
        d.sections.find((v) => v.id === activeId).align = k;
      }, 'محاذاة بند');
      renderAll();
    },
    undo: () => undo(false),
    redo: () => undo(true),
    bold: () => surface.bold(),
    insert: (_, b) => insertMenu(b),
    insertField: (id) => insertField(findField(id)),
    insertRef: (sid) => {
      const target = findSection(sid);
      if (!target) return;
      insertField({ id: 'ref.' + sid, label: 'إحالة: ' + (target.title || sid) });
    },
    fieldNew: () => fieldDialog(),
    fieldEdit: fieldDialog,
    saveField,
    fieldDelete: askRemove,
    removeField,
    uses: (id, b) => usages(b, id),
    spot: showSpot,
    pick: pickField,
    zoomIn: () => zoomTo(zoom + 10),
    zoomOut: () => zoomTo(zoom - 10),
    zoomReset: () => zoomTo(100),
    preview: previewDialog,
    export: (_, b) => exportMenu(b),
    word: () => output('docx'),
    print: () => output('print'),
    previewWord: () => output('docx', true),
    previewPrint: () => output('print', true),
    backup,
  };
  async function run(action, key = '', button = null) {
    if (!inDoc()) return;
    try {
      if (Object.hasOwn(actions, action)) await actions[action](key, button);
    } catch (e) {
      failure(e);
    }
  }
  function connect() {
    events(run);
    $('#fieldSearch').addEventListener('input', () => {
      fields();
      $('#fieldScroll').scrollTop = 0;
    });
    $('#fieldList').addEventListener('input', (e) => {
      const el = e.target,
        key = el.dataset.field;
      if (!key || !findField(key)) return;
      try {
        const changed = commitChange(
          (d) => {
            d.fields.find((x) => x.id === key).value = el.value;
          },
          'تحديث بيانات العقد',
          'field.' + key,
        );
        if (changed) {
          surface.update(findField(key));
          stats();
        }
      } catch (err) {
        failure(err);
      }
    });
    $('#fieldList').addEventListener('focusin', (e) => {
      if (e.target.dataset.field) selected(e.target.dataset.field);
    });
    $('#fieldList').addEventListener('focusout', (e) => {
      if (e.target.dataset.field) selected('');
    });
    $('#import').addEventListener('change', (e) => importFile(e.target.files[0]));
    $('#importDocxInput').addEventListener('change', (e) => handleDocxImport(e.target.files[0]));
    $('#dlg').addEventListener('input', (e) => {
      if (e.target.hasAttribute('data-prop')) refreshProposals();
      else if ($('#dialogError')) dialogError('');
    });
    $('#toolbar').addEventListener('pointerdown', () => surface.capture());
    document.addEventListener('keydown', (e) => {
      const key = e.key.toLowerCase();
      if (!(e.ctrlKey || e.metaKey) || e.isComposing || e.altKey) return;
      if (modal.open) {
        if (key === 'p') {
          e.preventDefault();
          if ($('#previewPaper') && previewPin) run('previewPrint');
          else toast('أغلق النافذة أو افتح المعاينة للطباعة.');
        }
        return;
      }
      if (key === 's' || key === 'p') {
        e.preventDefault();
        run(key === 's' ? 'save' : 'print');
        return;
      }
      if (e.target.id === 'fieldSearch') return;
      if (['z', 'y'].includes(key)) {
        e.preventDefault();
        run(key === 'y' || e.shiftKey ? 'redo' : 'undo');
      }
      if (key === 'b' && e.target.closest('.hText,.bodyText')) {
        e.preventDefault();
        if (e.target.closest('.bodyText')) run('bold');
      }
    });
    const tocBox = $('#toc');
    tocBox.addEventListener('dragstart', (e) => {
      const row = e.target.closest('.tocrow');
      if (!row) return;
      dragged = row.dataset.sid;
      e.dataTransfer.setData('text/plain', dragged);
      e.dataTransfer.effectAllowed = 'move';
    });
    tocBox.addEventListener('dragover', (e) => {
      const row = e.target.closest('.tocrow');
      if (!dragged || !row) return;
      e.preventDefault();
      $$('.tocrow').forEach((n) => n.classList.toggle('drop', n === row));
    });
    const endDrag = () => {
      dragged = '';
      $$('.tocrow').forEach((n) => n.classList.remove('drop'));
    };
    tocBox.addEventListener('drop', (e) => {
      e.preventDefault();
      const target = e.target.closest('.tocrow');
      if (target && dragged)
        moveSection(
          dragged,
          doc().sections.findIndex((s) => s.id === target.dataset.sid),
        );
      endDrag();
    });
    tocBox.addEventListener('dragend', endDrag);
    const invalidatePrint = () => {
      $('#printRoot').innerHTML =
        '<p>استخدم «تصدير ← طباعة أو حفظ PDF» من المحرّر لإعداد مراجعة سليمة.</p>';
    };
    invalidatePrint();
    window.addEventListener('afterprint', invalidatePrint);
    window.addEventListener('beforeunload', (e) => {
      if (session.info().dirty) {
        e.preventDefault();
        e.returnValue = '';
      }
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden && session.info().dirty && !session.info().stale) session.flush().catch(failure);
    });
    media.addEventListener('change', () => closeRails());
  }
  async function boot() {
    hydrate();
    store = await MatnStore.create();
    session = MatnSession.create(store, { status: setStatus, failure });
    const records = await store.all(),
      chosen = lastFile(),
      previous = records.find((r) => r.id === chosen) || records[0];
    if (previous) session.open(previous);
    else await session.start(T.sale(), 'مثال تجريبي');
    connect();
    resetView();
    document.documentElement.dataset.ready = 'true';
    document.documentElement.dataset.storage = store.persistent ? 'indexeddb' : 'memory';
  }
  boot().catch((e) => {
    document.documentElement.dataset.ready = 'error';
    toast('تعذّر بدء المحرّر: ' + e.message, true);
  });
})();
