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
  const LIFECYCLE_STATES = ['DRAFT', 'VALIDATED', 'SIGNED', 'REGISTERED', 'PUBLISHED', 'ARCHIVED'];
  const STATE_LABELS = {
    DRAFT: 'مسودة (DRAFT)',
    VALIDATED: 'مصادَق عليها (VALIDATED)',
    SIGNED: 'موقّعة (SIGNED)',
    REGISTERED: 'مسجّلة (REGISTERED)',
    PUBLISHED: 'مُشهَرة (PUBLISHED)',
    ARCHIVED: 'مؤرشفة (ARCHIVED)',
  };
  const ALLOWED_TRANSITIONS = {
    DRAFT: ['VALIDATED'],
    VALIDATED: ['SIGNED', 'DRAFT'],
    SIGNED: ['REGISTERED'],
    REGISTERED: ['PUBLISHED', 'ARCHIVED'],
    PUBLISHED: ['ARCHIVED'],
    ARCHIVED: [],
  };
  function canonical(value) {
    if (value === null || typeof value !== 'object') return JSON.stringify(value);
    if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
    const keys = Object.keys(value).sort();
    return (
      '{' +
      keys
        .filter((k) => value[k] !== undefined)
        .map((k) => JSON.stringify(k) + ':' + canonical(value[k]))
        .join(',') +
      '}'
    );
  }
  const shaK = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ]);
  const utf8Enc = new TextEncoder();
  function sha256(input) {
    const bytes = input instanceof Uint8Array ? input : utf8Enc.encode(typeof input === 'string' ? input : canonical(input));
    const bitLen = bytes.length * 8;
    const padLen = ((bytes.length + 9 + 63) >> 6) << 6;
    const msg = new Uint8Array(padLen);
    msg.set(bytes);
    msg[bytes.length] = 0x80;
    const hi = Math.floor(bitLen / 0x100000000);
    const lo = bitLen >>> 0;
    msg[padLen - 8] = (hi >>> 24) & 255;
    msg[padLen - 7] = (hi >>> 16) & 255;
    msg[padLen - 6] = (hi >>> 8) & 255;
    msg[padLen - 5] = hi & 255;
    msg[padLen - 4] = (lo >>> 24) & 255;
    msg[padLen - 3] = (lo >>> 16) & 255;
    msg[padLen - 2] = (lo >>> 8) & 255;
    msg[padLen - 1] = lo & 255;
    let h0 = 0x6a09e667,
      h1 = 0xbb67ae85,
      h2 = 0x3c6ef372,
      h3 = 0xa54ff53a,
      h4 = 0x510e527f,
      h5 = 0x9b05688c,
      h6 = 0x1f83d9ab,
      h7 = 0x5be0cd19;
    const w = new Uint32Array(64);
    const rotr = (n, c) => (n >>> c) | (n << (32 - c));
    for (let off = 0; off < padLen; off += 64) {
      for (let i = 0; i < 16; i++) {
        const j = off + i * 4;
        w[i] = ((msg[j] << 24) | (msg[j + 1] << 16) | (msg[j + 2] << 8) | msg[j + 3]) >>> 0;
      }
      for (let i = 16; i < 64; i++) {
        const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
        const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
      }
      let a = h0,
        b = h1,
        c = h2,
        d = h3,
        e = h4,
        f = h5,
        g = h6,
        h = h7;
      for (let i = 0; i < 64; i++) {
        const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        const ch = (e & f) ^ (~e & g);
        const temp1 = (h + S1 + ch + shaK[i] + w[i]) >>> 0;
        const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const temp2 = (S0 + maj) >>> 0;
        h = g;
        g = f;
        f = e;
        e = (d + temp1) >>> 0;
        d = c;
        c = b;
        b = a;
        a = (temp1 + temp2) >>> 0;
      }
      h0 = (h0 + a) >>> 0;
      h1 = (h1 + b) >>> 0;
      h2 = (h2 + c) >>> 0;
      h3 = (h3 + d) >>> 0;
      h4 = (h4 + e) >>> 0;
      h5 = (h5 + f) >>> 0;
      h6 = (h6 + g) >>> 0;
      h7 = (h7 + h) >>> 0;
    }
    return [h0, h1, h2, h3, h4, h5, h6, h7].map((x) => x.toString(16).padStart(8, '0')).join('');
  }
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
    const sections = obj.sections.map((s) => {
      const out = {
        id: key(s.id, heads),
        title: line(s.title, 150),
        text: str(s.text, 30000),
        align: ['right', 'justify', 'left', 'center'].includes(s.align) ? s.align : 'right',
      };
      if (typeof s.clauseCode === 'string' && s.clauseCode.trim()) {
        out.clauseCode = line(s.clauseCode.trim(), 100);
      }
      return out;
    });
    if (sections.reduce((t, s) => t + s.text.length, 0) > 250000) die('حجم المستند أكبر من حد التجربة.');
    if (sections.reduce((a, s) => a + slots(s.text).length, 0) > 2500)
      die('أقصى عدد لمواضع الحقول هو 2500');
    const clean = { title: line(obj.title, 130), ref: line(obj.ref, 60), sample: !!obj.sample, fields, sections };
    if (typeof obj.contractTypeId === 'string' && obj.contractTypeId.trim()) {
      clean.contractTypeId = line(obj.contractTypeId.trim(), 80);
    }
    if (obj.partyRoles && typeof obj.partyRoles === 'object' && !Array.isArray(obj.partyRoles)) {
      const roles = {};
      for (const [k, v] of Object.entries(obj.partyRoles)) {
        if (/^[A-Za-z][A-Za-z0-9_.-]{0,79}$/.test(k) && v && typeof v === 'object') {
          roles[k] = clone(v);
        }
      }
      if (Object.keys(roles).length) clean.partyRoles = roles;
    }
    if (obj.docStyle && typeof obj.docStyle === 'object' && !Array.isArray(obj.docStyle)) {
      const st = {};
      if (typeof obj.docStyle.fontFamily === 'string' && obj.docStyle.fontFamily.trim()) {
        st.fontFamily = line(obj.docStyle.fontFamily.trim(), 80);
      }
      if (obj.docStyle.mar && typeof obj.docStyle.mar === 'object') {
        st.mar = {
          top: Number(obj.docStyle.mar.top) || 1134,
          right: Number(obj.docStyle.mar.right) || 1191,
          bottom: Number(obj.docStyle.mar.bottom) || 1247,
          left: Number(obj.docStyle.mar.left) || 1191,
        };
      }
      if (typeof obj.docStyle.headerText === 'string' && obj.docStyle.headerText.trim()) {
        st.headerText = line(obj.docStyle.headerText.trim(), 180);
      }
      if (typeof obj.docStyle.footerText === 'string' && obj.docStyle.footerText.trim()) {
        st.footerText = line(obj.docStyle.footerText.trim(), 180);
      }
      if (Object.keys(st).length) clean.docStyle = st;
    }
    return clean;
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
  function commit(before, d, expected, why = 'تعديل', time = Date.now(), nextMeta = undefined) {
    let doc = cleanProject(d),
      head = before?.rev || 0,
      prior = before?.doc,
      priorMeta = before?.meta || {},
      effectiveMeta = nextMeta !== undefined ? clone(nextMeta) : clone(priorMeta);
    if (head !== expected) die('STALE');
    const contentChanged = !!prior && canonical(doc) !== canonical(prior);
    const currentStatus = priorMeta.status || 'DRAFT';
    if (
      contentChanged &&
      ['SIGNED', 'REGISTERED', 'PUBLISHED', 'ARCHIVED'].includes(currentStatus)
    ) {
      die('المستند مجمّد بعد تسجيل حالة التوقيع؛ أنشئ تصحيحًا مرتبطًا بدل تعديل الأصل.');
    }
    if (contentChanged && currentStatus === 'VALIDATED') {
      const log = Array.isArray(effectiveMeta.stateLog) ? effectiveMeta.stateLog : [];
      effectiveMeta = {
        ...effectiveMeta,
        status: 'DRAFT',
        stateLog: [
          ...log,
          { from: 'VALIDATED', to: 'DRAFT', actor: 'system', note: 'تعديل المحتوى أبطل الاعتماد', time },
        ],
      };
    }
    const nextStatus = effectiveMeta.status || 'DRAFT';
    if (prior && nextStatus !== currentStatus) {
      if (!(ALLOWED_TRANSITIONS[currentStatus] || []).includes(nextStatus)) {
        die(`انتقال حالة غير مسموح: من ${currentStatus} إلى ${nextStatus}`);
      }
      const log = Array.isArray(effectiveMeta.stateLog) ? effectiveMeta.stateLog : [];
      const last = log.at(-1);
      if (last?.from !== currentStatus || last?.to !== nextStatus) {
        die('يلزم سجل انتقال حالة صالح ومتصل بالحالة السابقة.');
      }
      if ((nextStatus === 'VALIDATED' || nextStatus === 'SIGNED') && !assess(doc).ready) {
        die('لا يمكن اعتماد أو توقيع مستند غير جاهز.');
      }
    }
    if (
      prior &&
      canonical(doc) === canonical(prior) &&
      canonical(effectiveMeta) === canonical(priorMeta) &&
      before?.sha256
    ) {
      return before;
    }
    const prevHash = before?.sha256 || '0'.repeat(64);
    const revSha = sha256(canonical({ doc, meta: effectiveMeta, prevHash }));
    let next = { rev: head + 1, why, time, doc, meta: effectiveMeta, prevHash, sha256: revSha };
    return {
      ...next,
      id: before?.id || id(),
      history: [...(before?.history || []), next].slice(-30),
      events: before?.events || [],
      ...(before?.approvals ? { approvals: clone(before.approvals) } : {}),
    };
  }
  function verifyChain(history = []) {
    if (!Array.isArray(history) || !history.length) {
      return { ok: true, checked: 0, tailHash: null };
    }
    for (let i = 0; i < history.length; i++) {
      const entry = history[i];
      if (!entry || typeof entry !== 'object') {
        return { ok: false, brokenAtRev: i + 1, reason: 'سجل مراجعة غير صالح' };
      }
      if (i > 0 && entry.prevHash !== history[i - 1].sha256) {
        return {
          ok: false,
          brokenAtRev: entry.rev,
          reason: 'انقطاع سلسلة prevHash عند المراجعة ' + entry.rev,
        };
      }
      const expected = sha256(
        canonical({
          doc: entry.doc,
          meta: entry.meta || {},
          prevHash: entry.prevHash || '0'.repeat(64),
        }),
      );
      if (entry.sha256 !== expected) {
        return {
          ok: false,
          brokenAtRev: entry.rev,
          reason: 'تطابق SHA-256 مكسور عند المراجعة ' + entry.rev,
        };
      }
    }
    return { ok: true, checked: history.length, tailHash: history.at(-1).sha256 };
  }
  function transitionState(record, targetState, actor = '', note = '', time = Date.now()) {
    if (!record) die('لا يوجد سجل مستند نشط');
    if (!LIFECYCLE_STATES.includes(targetState)) die('حالة مستند غير معروفة: ' + targetState);
    const current = record.meta?.status || 'DRAFT';
    if (current === targetState) return record;
    if (targetState === 'VALIDATED' && !assess(record.doc).ready) {
      die('لا يمكن اعتماد مستند غير جاهز؛ عالج الأخطاء المانعة أولًا.');
    }
    if (targetState === 'SIGNED' && !assess(record.doc).ready) {
      die('لا يمكن تسجيل حالة التوقيع لمستند غير جاهز.');
    }
    const allowed = ALLOWED_TRANSITIONS[current] || [];
    if (!allowed.includes(targetState)) {
      die(`انتقال حالة غير مسموح: من ${current} إلى ${targetState}`);
    }
    const prevLog = Array.isArray(record.meta?.stateLog) ? record.meta.stateLog : [];
    const nextMeta = {
      ...(record.meta || {}),
      status: targetState,
      stateLog: [...prevLog, { from: current, to: targetState, actor, note, time }],
    };
    return commit(
      record,
      record.doc,
      record.rev,
      'انتقال الحالة: ' + (STATE_LABELS[targetState] || targetState),
      time,
      nextMeta,
    );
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
    // Party bindings contain identity snapshots and belong to a draft, never a template.
    delete copy.partyRoles;
    return copy;
  }
  function freeze(x) {
    if (x && typeof x === 'object') {
      Object.values(x).forEach(freeze);
      Object.freeze(x);
    }
    return x;
  }
  function snap(record, expected, layoutVersion = 'matn-a4-v1', opts = {}) {
    if (!record || record.rev !== expected) die('STALE');
    if (layoutVersion !== 'matn-a4-v1') die('إصدار التخطيط غير مدعوم: ' + layoutVersion);
    if (!assess(record.doc).ready) die('يلزم معالجة الملاحظات المانعة أولًا');
    let view = render(record.doc);
    if (opts && opts.banner) view = { ...view, banner: opts.banner };
    const out = { id: record.id, revision: record.rev, stamp: record.time, layoutVersion, view };
    if (opts && opts.documentRole) out.documentRole = opts.documentRole;
    if (opts && opts.masterStyle) out.masterStyle = clone(opts.masterStyle);
    return freeze(out);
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
    verifyChain,
    transitionState,
    canonical,
    sha256,
    LIFECYCLE_STATES,
    STATE_LABELS,
    ALLOWED_TRANSITIONS,
    project,
    importProject,
    freshTemplate,
    snap,
  };
});
