/* Matn — independent document domain. No DOM, network or persistence. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnCore = api;
})(globalThis, function () {
  'use strict';
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const id = () =>
    globalThis.crypto?.randomUUID?.() ||
    'k' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
  const ord = [
    'الأول',
    'الثاني',
    'الثالث',
    'الرابع',
    'الخامس',
    'السادس',
    'السابع',
    'الثامن',
    'التاسع',
    'العاشر',
    'الحادي عشر',
    'الثاني عشر',
    'الثالث عشر',
    'الرابع عشر',
    'الخامس عشر',
    'السادس عشر',
    'السابع عشر',
    'الثامن عشر',
    'التاسع عشر',
    'العشرون',
  ];
  const prefix = (i) => 'البند ' + (ord[i] || String(i + 1));
  const types = {
    person: 'اسم شخص',
    text: 'نص',
    date: 'تاريخ',
    money: 'مبلغ بالدينار',
    area: 'مساحة',
    number: 'عدد',
    duration: 'مدة بالشهور',
    code: 'مرجع',
  };
  const months = [
    'جانفي',
    'فيفري',
    'مارس',
    'أفريل',
    'ماي',
    'جوان',
    'جويلية',
    'أوت',
    'سبتمبر',
    'أكتوبر',
    'نوفمبر',
    'ديسمبر',
  ];
  const norm = (x) =>
    String(x ?? '')
      .normalize('NFC')
      .trim();
  const label = (x) => norm(x).replace(/\s+/gu, ' ');
  const digits = (x) =>
    norm(x)
      .replace(/[٠-٩]/g, (n) => n.charCodeAt(0) - 1632)
      .replace(/[۰-۹]/g, (n) => n.charCodeAt(0) - 1776);
  const day = () => {
    const d = new Date();
    return [
      d.getFullYear(),
      String(d.getMonth() + 1).padStart(2, '0'),
      String(d.getDate()).padStart(2, '0'),
    ].join('-');
  };
  const REF = /\{\{([A-Za-z][A-Za-z0-9_.-]{0,79})\}\}/g;
  const die = (s) => {
    throw new Error(s);
  };
  function valueCheck(f, raw = f.value) {
    let v = norm(raw);
    if (!v) return { empty: true, value: '', error: f.required ? 'هذا الحقل مطلوب' : '' };
    const error = (s) => ({ error: s, value: v, empty: false });
    if (v.length > 400 || /[\u0000-\u001f]/u.test(v)) return error('استخدم قيمة من سطر واحد، حتى 400 محرف');
    if (f.kind === 'date') {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(v) || v < '0001-01-01') return error('أدخل تاريخًا صحيحًا');
      const d = new Date(v + 'T00:00:00Z');
      if (!Number.isFinite(+d) || d.toISOString().slice(0, 10) !== v) return error('التاريخ غير صالح');
    }
    if (['area', 'money', 'number', 'duration'].includes(f.kind)) {
      let a = digits(v).replace(/[٫,]/g, '.');
      if (/^\d{1,3}([\s٬]\d{3})+(\.\d+)?$/.test(a)) a = a.replace(/[\s٬]/gu, '');
      const integer = ['duration', 'number'].includes(f.kind);
      if (!(integer ? /^\d{1,13}$/ : /^\d{1,13}(\.\d{1,2})?$/).test(a))
        return error(
          integer ? 'استخدم عددًا صحيحًا غير سالب' : 'أدخل قيمة رقمية بمنزلتين عشريتين على الأكثر',
        );
      let [i, r = ''] = a.split('.');
      i = i.replace(/^0+(?=\d)/, '');
      r = r.replace(/0+$/, '');
      v = i + (r ? '.' + r : '');
      if (['duration', 'area'].includes(f.kind) && v === '0')
        return error('يجب أن تكون القيمة أكبر من صفر');
    }
    return { empty: false, error: '', value: v };
  }
  function format(f) {
    if (!f) return 'حقل غير معرّف';
    let test = valueCheck(f);
    if (test.empty) return f.label;
    if (test.error) return f.value;
    let v = test.value;
    if (f.kind === 'date') {
      let [y, m, d] = v.split('-');
      return `${+d} ${months[Number(m) - 1]} ${y}`;
    }
    if (f.kind === 'money' || f.kind === 'area') {
      let [n, r = ''] = v.split('.');
      n = n.replace(/\B(?=(\d{3})+(?!\d))/g, '\u202f');
      return f.kind === 'money' ? n + ',' + r.padEnd(2, '0') + ' دج' : n + (r ? ',' + r : '') + ' م²';
    }
    if (f.kind === 'duration') {
      if (v === '1') return 'شهر واحد';
      if (v === '2') return 'شهرين';
      return v + ' ' + (+v >= 3 && +v <= 10 ? 'أشهر' : 'شهرًا');
    }
    return v;
  }
  function slots(t) {
    return [...t.matchAll(REF)]
      .filter((m) => !m[1].startsWith('ref.'))
      .map((m) => ({ key: m[1], start: m.index, length: m[0].length }));
  }
  function clauseRefs(t) {
    return [...t.matchAll(REF)]
      .filter((m) => m[1].startsWith('ref.'))
      .map((m) => ({ targetId: m[1].slice(4), start: m.index, length: m[0].length }));
  }
  function listSlots(doc) {
    const a = [];
    doc.sections.forEach((s, i) =>
      slots(s.text).forEach((o) => a.push({ ...o, section: i, sid: s.id, position: a.length })),
    );
    return a;
  }
  function uses(d, key) {
    return listSlots(d).filter((x) => x.key === key);
  }
  function cleanProject(obj) {
    if (
      !obj ||
      !Array.isArray(obj.fields) ||
      !Array.isArray(obj.sections) ||
      !obj.sections.length ||
      obj.sections.length > 150 ||
      obj.fields.length > 350
    )
      die('ملف غير صالح أو يتجاوز حدّ المشروع المحلي');
    const str = (v, n) => {
      if (
        typeof v !== 'string' ||
        v.length > n ||
        /[\u0000-\u0008\u000b\u000c\u000e-\u001f\uFFFE\uFFFF\uD800-\uDFFF]/u.test(v)
      )
        die('راجع نوع الحقول وأطوال النصوص.');
      return v;
    };
    const line = (v, n) => {
      str(v, n);
      if (/[\r\n\t]/.test(v)) die('يتطلب هذا الحقل سطرًا واحدًا');
      return v;
    };
    const fs = new Set(),
      heads = new Set(),
      names = new Set();
    const key = (v, set) => {
      if (
        typeof v !== 'string' ||
        !/^[a-zA-Z][a-zA-Z0-9_.-]{0,79}$/.test(v) ||
        set.has(v) ||
        ['constructor', 'prototype', '__proto__'].includes(v)
      )
        die('معرّف غير صالح أو مكرر');
      set.add(v);
      return v;
    };
    const fields = obj.fields.map((f) => {
      if (
        !f ||
        typeof f.kind !== 'string' ||
        !Object.hasOwn(types, f.kind) ||
        typeof f.required !== 'boolean'
      )
        die('تعريف حقل غير صالح');
      let l = label(line(f.label, 70));
      if (!l || /[\[\]{}\n]/.test(l) || names.has(l)) die('اختر اسمًا فريدًا لكل حقل');
      names.add(l);
      return {
        id: key(f.id, fs),
        label: l,
        kind: f.kind,
        required: f.required,
        group: line(f.group || 'أخرى', 40),
        value: line(f.value, 400),
      };
    });
    const sections = obj.sections.map((s) => ({
      id: key(s.id, heads),
      title: line(s.title, 150),
      text: str(s.text, 30000),
      align: ['right', 'justify', 'left', 'center'].includes(s.align) ? s.align : 'right',
    }));
    if (sections.reduce((t, s) => t + s.text.length, 0) > 250000) die('حجم المستند أكبر من حد التجربة.');
    if (sections.reduce((a, s) => a + slots(s.text).length, 0) > 2500)
      die('أقصى عدد لمواضع الحقول هو 2500');
    return { title: line(obj.title, 130), ref: line(obj.ref, 60), sample: !!obj.sample, fields, sections };
  }
  function assess(doc) {
    const errors = [],
      notes = [],
      fs = new Map(doc.fields.map((f) => [f.id, f]));
    const counts = new Map();
    const titles = new Set();
    const spots = listSlots(doc);
    const err = (message, extra = {}) => errors.push({ message, ...extra });
    if (!norm(doc.title) || !norm(doc.ref)) err('أكمل عنوان المستند ومرجعه', { meta: true });
    doc.sections.forEach((s, i) => {
      const name = label(s.title),
        extra = { sid: s.id };
      if (!name) err('ينقص عنوان ' + prefix(i), extra);
      if (titles.has(name) && name) notes.push({ message: 'عنوان مكرر: ' + name, ...extra });
      titles.add(name);
      if (!norm(s.text.replace(/\*\*/g, ''))) err('لا يوجد نص في ' + (name || prefix(i)), extra);
      if (/[\[\]{}]/.test(s.text.replace(REF, '')) || /[\[\]{}]/.test(s.title))
        err('رمز غير معرّف في ' + (name || prefix(i)) + '؛ راجع المصدر', extra);
      if ((s.text.match(/\*\*/g) || []).length % 2)
        err('تنسيق عريض غير مغلق في ' + (name || prefix(i)), extra);
      for (const cr of clauseRefs(s.text)) {
        if (!doc.sections.some((t) => t.id === cr.targetId))
          err('إحالة في ' + (name || prefix(i)) + ' إلى بند غير موجود', extra);
      }
    });
    for (const o of spots) {
      if (!fs.has(o.key)) err('متغيّر غير معرّف في ' + prefix(o.section), { sid: o.sid });
      counts.set(o.key, (counts.get(o.key) || 0) + 1);
    }
    for (const f of doc.fields) {
      const v = valueCheck(f);
      if (!counts.has(f.id)) notes.push({ message: f.label + ': غير مستخدم في النص', fid: f.id });
      else if (v.error) err(f.label + ': ' + v.error, { fid: f.id });
    }
    // Advisory checks in the supplied sample models. These are not legal or identity checks.
    for (const [a, b] of [
      ['seller', 'buyer'],
      ['owner', 'tenant'],
      ['debtor', 'lender'],
    ]) {
      const l = fs.get(a),
        r = fs.get(b);
      if (l && r && counts.has(a) && counts.has(b) && norm(l.value) && label(l.value) === label(r.value))
        notes.push({ message: l.label + ' و' + r.label + ' متطابقان. تحقّق من الهوية والصفة.', fid: b });
    }
    const date = fs.get('date'),
      delivery = fs.get('delivery');
    if (
      date?.kind === 'date' &&
      delivery?.kind === 'date' &&
      counts.has('delivery') &&
      counts.has('date') &&
      norm(delivery.value) &&
      norm(date.value) &&
      !valueCheck(date).error &&
      !valueCheck(delivery).error &&
      norm(delivery.value) < norm(date.value)
    )
      notes.push({ message: 'تاريخ التسليم يسبق التحرير. راجع تسلسل التاريخين.', fid: 'delivery' });
    return { errors, notes, counts, spots, ready: !errors.length };
  }
  function marked(doc, s) {
    const dict = new Map(doc.fields.map((f) => [f.id, f]));
    const secIdx = new Map((doc.sections || []).map((x, idx) => [x.id, idx]));
    const out = [];
    let b = false;
    for (const part of s.text.split(/(\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}|\*\*)/g)) {
      if (!part) continue;
      if (part === '**') {
        b = !b;
        continue;
      }
      if (/^\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}$/.test(part)) {
        const key = part.slice(2, -2);
        if (key.startsWith('ref.')) {
          const targetId = key.slice(4);
          const idx = secIdx.get(targetId);
          out.push({
            text: idx !== undefined ? prefix(idx) : '[إحالة مفقودة]',
            refTarget: targetId,
            bold: b,
          });
          continue;
        }
        const f = dict.get(key);
        out.push({
          text: f ? (norm(f.value) ? format(f) : f.required ? '[' + f.label + ']' : '—') : '[' + key + ']',
          key,
          bold: b,
        });
      } else out.push({ text: part, bold: b });
    }
    return out;
  }
  function notice(v) {
    return v.sample ? 'مسودة تجريبية غير مخصّصة للتوقيع' : 'مسودة للمراجعة • غير معتمدة';
  }
  function render(d) {
    return {
      title: d.title,
      ref: d.ref,
      sample: d.sample,
      notice: notice(d),
      sections: d.sections.map((s, i) => ({
        id: s.id,
        head: prefix(i) + ' · ' + s.title,
        title: s.title,
        align: s.align,
        runs: marked(d, s),
      })),
    };
  }
  function plain(d) {
    let r = render(d);
    return [r.title, ...r.sections.flatMap((s) => [s.head, s.runs.map((t) => t.text).join('')])].join('\n');
  }
  function source(d) {
    const labels = new Map(d.fields.map((f) => [f.id, f.label]));
    return d.sections
      .map(
        (s) =>
          '# ' +
          s.title +
          '\n' +
          s.text.replace(REF, (a, k) => (labels.has(k) ? '[' + labels.get(k) + ']' : a)),
      )
      .join('\n\n');
  }
  function readSource(doc, s) {
    if (typeof s !== 'string' || s.length > 250000) die('المصدر طويل أكثر من اللازم');
    const d = clone(doc),
      map = new Map(d.fields.map((f) => [label(f.label), f.id]));
    let parts = [];
    for (const line of s.replace(/\r\n?/g, '\n').split('\n')) {
      if (/^#\s+/u.test(line)) {
        const title = label(line.slice(1));
        if (!title || /[\[\]{}]/.test(title)) die('أدخل عنوانًا ثابتًا غير فارغ بعد #');
        parts.push({ title, body: [] });
      } else if (!parts.length) {
        if (norm(line)) die('ابدأ بسطر عنوان: # اسم البند');
      } else parts.at(-1).body.push(line);
    }
    if (!parts.length || parts.length > 150) die('أدخل من بند واحد إلى 150 بندًا');
    const used = new Set();
    d.sections = parts.map((p, i) => {
      let body = p.body.join('\n').trim();
      const bodyWithoutRefs = body.replace(/\{\{ref\.[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}/g, '');
      if (/[{}]/.test(bodyWithoutRefs) || /[\[\]]/.test(bodyWithoutRefs.replace(/\[[^\[\]\n]+\]/g, '')))
        die('تحقّق من الأقواس في بند «' + p.title + '»');
      const t = body.replace(/\[([^\[\]\n]+)\]/g, (m, a) => {
        let l = label(a);
        if (!l || l.length > 70) die('اسم الحقل فارغ أو طويل');
        if (!map.has(l)) {
          const k = 'f' + id();
          d.fields.push({ id: k, label: l, kind: 'text', required: true, group: 'حقول إضافية', value: '' });
          map.set(l, k);
        }
        return '{{' + map.get(l) + '}}';
      });
      const old = doc.sections.find((o) => o.title === p.title && !used.has(o.id));
      const sid = old ? old.id : 's' + id();
      used.add(sid);
      return { id: sid, title: p.title, text: t, align: old?.align || 'right' };
    });
    return cleanProject(d);
  }
  // No first-wins/last-wins. Accept one distinct, nonblank validated proposal per key.
  function reconcile(doc, entries, clear = []) {
    const fs = new Map(doc.fields.map((f) => [f.id, f])),
      groups = new Map(),
      errors = [],
      conflicts = [];
    for (const key of clear) if (!fs.has(key)) die('معرّف غير معروف');
    for (const { key, value } of entries) {
      const f = fs.get(key);
      if (!f) die('حقل غير معروف');
      const result = valueCheck(f, value);
      if (result.empty) continue;
      if (result.error) {
        errors.push(f.label + ': ' + result.error);
        continue;
      }
      if (!groups.has(key)) groups.set(key, new Set());
      groups.get(key).add(result.value);
    }
    for (const [key, vs] of groups)
      if (vs.size > 1 || clear.includes(key))
        conflicts.push({ key, label: fs.get(key).label, values: [...vs] });
    if (conflicts.length || errors.length) return { ok: false, doc: clone(doc), conflicts, errors };
    const next = clone(doc);
    for (const f of next.fields) {
      if (clear.includes(f.id)) f.value = '';
      else if (groups.has(f.id)) f.value = groups.get(f.id).values().next().value;
    }
    return { ok: true, doc: next, conflicts, errors };
  }
  function difference(d1, d2) {
    if (!d1) return ['إنشاء المستند'];
    let changes = [];
    if (d1.title !== d2.title || d1.ref !== d2.ref) changes.push('العنوان أو المرجع');
    for (const f of d2.fields) {
      const was = d1.fields.find((x) => x.id === f.id);
      if (!was || JSON.stringify(f) !== JSON.stringify(was)) changes.push(f.label);
    }
    if (d1.fields.some((f) => !d2.fields.some((t) => f.id === t.id))) changes.push('إزالة حقل');
    for (const s of d2.sections) {
      const old = d1.sections.find((t) => s.id === t.id);
      if (!old || JSON.stringify(old) !== JSON.stringify(s)) changes.push(s.title || 'بند بلا عنوان');
    }
    if (d1.sections.map((s) => s.id).join('/') !== d2.sections.map((s) => s.id).join('/'))
      changes.push('ترتيب البنود أو عددها');
    return changes;
  }
  function commit(before, d, expected, why = 'تعديل', time = Date.now()) {
    let doc = cleanProject(d),
      head = before?.rev || 0,
      prior = before?.doc;
    if (head !== expected) die('STALE');
    if (prior && JSON.stringify(doc) === JSON.stringify(prior)) return before;
    let next = { rev: head + 1, why, time, doc };
    return {
      ...next,
      id: before?.id || id(),
      history: [...(before?.history || []), next].slice(-30),
      events: before?.events || [],
    };
  }
  function project(d) {
    return { format: 'matn-document', version: 1, document: cleanProject(d) };
  }
  function importProject(payload) {
    let x = typeof payload === 'string' ? JSON.parse(payload) : payload;
    if (!x || x.format !== 'matn-document' || x.version !== 1)
      die('يلزم ملف مشروع مَتْن بصيغة JSON والإصدار 1');
    const d = cleanProject(x.document);
    if (listSlots(d).some((t) => !d.fields.some((f) => f.id === t.key)))
      die('المشروع يحتوي مرجعًا غير معرّف');
    return d;
  }
  function freshTemplate(d) {
    const copy = clone(d);
    copy.fields.forEach((f) => (f.value = ''));
    copy.ref = '';
    copy.sample = false;
    return copy;
  }
  function freeze(x) {
    if (x && typeof x === 'object') {
      Object.values(x).forEach(freeze);
      Object.freeze(x);
    }
    return x;
  }
  function snap(record, expected, layoutVersion = 'matn-a4-v1') {
    if (!record || record.rev !== expected) die('STALE');
    if (layoutVersion !== 'matn-a4-v1') die('إصدار التخطيط غير مدعوم: ' + layoutVersion);
    if (!assess(record.doc).ready) die('يلزم معالجة الملاحظات المانعة أولًا');
    let view = render(record.doc);
    return freeze({ id: record.id, revision: record.rev, stamp: record.time, layoutVersion, view });
  }
  return {
    clone,
    id,
    prefix,
    types,
    day,
    norm,
    label,
    format,
    valueCheck,
    cleanProject,
    slots,
    clauseRefs,
    listSlots,
    uses,
    assess,
    marked,
    notice,
    render,
    plain,
    source,
    readSource,
    reconcile,
    difference,
    commit,
    project,
    importProject,
    freshTemplate,
    snap,
  };
});
