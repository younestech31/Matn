'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { cases } = require('./binding-cases.json');
const C = require('../src/core.js');
const T = require('../src/templates.js');
const D = require('../src/docx.js');
const sample = () => C.cleanProject(T.sale());
const field = (kind, value, required = true) => ({ label: 'اختبار', id: 'f', kind, value, required });
const val = (kind, str) => C.valueCheck(field(kind, str));
const makeLab = () => ({ ...T.lab(), ref: 'MTN-TEST' });
const entries = (t) => t.entered.map((value, i) => ({ key: i < 2 ? 'name' : 'reference', value }));

test('01 | sale: eight definitions, twelve slots, six clauses, one usable document', () => {
  const d = sample(),
    a = C.assess(d);
  assert.equal(a.ready, true);
  assert.deepEqual([d.fields.length, a.spots.length, d.sections.length], [8, 12, 6]);
  assert.equal(a.counts.get('seller'), 3);
  assert.equal(a.counts.get('buyer'), 3);
  assert.equal(a.errors.length + a.notes.length, 0);
});
test('02 | changing one party updates every run, not the clauses or the other party', () => {
  const d = sample(),
    before = C.clone(d.sections);
  d.fields[0].value = 'طرف جديد';
  const text = C.plain(d);
  assert.equal(text.split('طرف جديد').length - 1, 3);
  assert.equal(text.split('ليلى مراد').length - 1, 3);
  assert.deepEqual(d.sections, before);
  assert.match(C.source(d), /\[اسم البائع\]/);
});
for (const [i, t] of cases.entries())
  test('0' + (i + 3) + ' | empirical fixture ' + t.id + ' replayed under the independent rule', () => {
    const d = makeLab();
    d.fields[0].value = 'أصل';
    d.fields[1].value = 'R0';
    const saved = C.clone(d);
    const r = C.reconcile(d, entries(t));
    assert.deepEqual(d, saved);
    if (t.id === 'A') {
      assert.equal(r.ok, true);
      const output = C.render(r.doc).sections.flatMap((s) => s.runs.filter((x) => x.key));
      assert.deepEqual(
        ['name', 'reference'].flatMap((k) => output.filter((o) => o.key === k).map((o) => o.text)),
        t.rendered,
      );
    } else {
      assert.equal(r.ok, false);
      assert.deepEqual(r.doc, d);
      assert.equal(r.conflicts.length, 1);
      assert.equal(r.conflicts[0].key, 'name');
      assert.deepEqual(r.conflicts[0].values, t.entered.slice(0, 2));
      assert.equal(C.plain(r.doc).includes('REF-Q7M4'), false);
      assert.notDeepEqual(t.rendered, t.reintroduced);
    }
  });
test('06 | blanks never clear; explicit clear blocks export of a used mandatory field', () => {
  const d = makeLab(),
    keep = C.reconcile(d, [{ key: 'name', value: '   ' }]);
  assert.deepEqual(keep.doc, d);
  const drop = C.reconcile(d, [], ['name']);
  assert.equal(drop.ok, true);
  assert.equal(drop.doc.fields[0].value, '');
  assert.equal(C.assess(drop.doc).ready, false);
  assert.equal(C.reconcile(d, [{ key: 'name', value: 'س' }], ['name']).ok, false);
});
test('07 | unknown field, invalid proposals and a conflicting group reject atomically', () => {
  const d = sample();
  assert.throws(() => C.reconcile(d, [{ key: 'ghost', value: 'س' }]));
  const r = C.reconcile(d, [
    { key: 'seller', value: 'تغيير' },
    { key: 'price', value: '-1' },
    { key: 'city', value: 'أ' },
    { key: 'city', value: 'ب' },
  ]);
  assert.equal(r.ok, false);
  assert.deepEqual(r.doc, d);
  assert.equal(r.errors.length, 1);
  assert.equal(r.conflicts.length, 1);
});
test('08 | NFC equivalence accepted; Arabic spelling and diacritics are not guessed', () => {
  const d = makeLab(),
    merge = (a, b) =>
      C.reconcile(d, [
        { key: 'name', value: a },
        { key: 'name', value: b },
      ]);
  assert(merge('ا\u0654مير', 'أمير').ok);
  assert(!merge('هدى', 'هدي').ok);
  assert(!merge('كريم', 'كَرِيم').ok);
});
test('09 | Arabic and Persian decimal input, Algerian presentation, exact string arithmetic', () => {
  assert.equal(val('money', '١٢٬٥٠٠٫٧٠').value, '12500.7');
  assert.equal(val('money', '۱۲ ۵۰۰,۷').value, '12500.7');
  assert.equal(C.format(field('money', '1234567890123.09')), '1\u202f234\u202f567\u202f890\u202f123,09 دج');
  assert.equal(C.format(field('area', '125.50')), '125,5 م²');
  const r = C.reconcile(sample(), [
    { key: 'price', value: '١٠٥٫٠' },
    { key: 'price', value: '105' },
  ]);
  assert.equal(r.ok, true);
});
test('10 | reject ambiguous grouping, excessive precision, scientific, negative, invalid durations', () => {
  for (const x of ['-5', '0.123', '1e3', '5,000', '12 34', '1.1.00', '١٢دج', '123456789012345'])
    assert.ok(val('money', x).error, x);
  assert.ok(val('area', '0').error);
  assert.ok(val('duration', '0').error);
  assert.ok(val('duration', '1.5').error);
  assert.equal(val('number', '٠٠١٢').value, '12');
  assert.equal(C.format(field('duration', '6')), '6 أشهر');
});
test('11 | a Gregorian date must be real; presentation uses the Algerian month name', () => {
  assert.ok(val('date', '2025-02-29').error);
  assert.ok(val('date', '2026-01-32').error);
  assert.ok(val('date', '01/01/2026').error);
  assert.equal(C.format(field('date', '2024-02-29')), '29 فيفري 2024');
});
test('12 | interpolation is one-pass: a field value cannot invoke a second variable or markup', () => {
  const d = sample();
  d.fields[0].value = '{{buyer}} **حرفي** <tag> & [اختبار]';
  const runs = C.render(d).sections.flatMap((s) => s.runs.filter((x) => x.key === 'seller'));
  assert.equal(runs.length, 3);
  assert(runs.every((t) => t.text === d.fields[0].value && !t.bold));
  assert.equal(C.uses(d, 'buyer').length, 3);
});
test('13 | source round trip keeps definitions, values, clause IDs, alignment, repeated links', () => {
  const d = sample();
  d.sections[2].align = 'justify';
  const next = C.readSource(d, C.source(d));
  assert.deepEqual(next, d);
  assert.equal(C.plain(next), C.plain(d));
});
test('14 | new bracketed names in source are created once and survive label rename by ID', () => {
  let d = C.readSource(T.blank(), '# حضر\r\n[الطرف  الأول] و[الطرف الأول]\n# التعيين\n[الطرف الأول]');
  assert.equal(d.fields.length, 1);
  const key = d.fields[0].id;
  assert.equal(C.uses(d, key).length, 3);
  d.fields[0].label = 'صفة محددة';
  d.fields[0].value = 'الفريق';
  assert.equal(C.source(d).split('[صفة محددة]').length, 4);
  assert.equal(C.plain(d).split('الفريق').length, 4);
});
test('15 | reject source without proper headings or with malformed slot syntax', () => {
  for (const text of [
    'نص قبل البند',
    '# [طرف]\nس',
    '# بند\n[حقل',
    '# بند\n[]',
    '# بند\n{{ghost}}',
    '# بند\n[[اسم]]',
    '# \nنص',
  ])
    assert.throws(() => C.readSource(sample(), text));
});
test('16 | invalid marks, missing content, title and dangling refs stop the snapshot', () => {
  for (const text of ['**ناقص', '{{missing}}', '[اسم]', '  ']) {
    const d = sample();
    d.sections[0].text = text;
    assert(!C.assess(d).ready);
    assert.throws(() => C.snap(C.commit(null, d, 0), 1));
  }
  const d = sample();
  d.ref = '';
  assert(!C.assess(d).ready);
});
test('17 | unused declarations and optional empty fields are distinguished', () => {
  const d = makeLab();
  d.fields[0].required = false;
  d.fields[0].value = '';
  d.fields.push({ ...field('text', ''), group: 'تجربة' });
  const a = C.assess(d);
  assert.equal(a.ready, true);
  assert.equal(a.notes.length, 1);
  assert.equal(C.plain(d).split('—').length - 1, 2);
});
test('18 | warning, not proof: matching party labels and reverse dates are advisory', () => {
  const d = sample();
  d.fields[0].value = d.fields[1].value;
  d.fields.at(-1).value = '2026-01-01';
  const s = C.assess(d);
  assert.equal(s.notes.length, 2);
  assert.equal(s.ready, true);
});
test('19 | strict local project envelope, no duplicate field IDs or names, no dangling imports', () => {
  const d = sample();
  assert.deepEqual(C.importProject(JSON.stringify(C.project(d))), d);
  assert.throws(() => C.importProject({ version: 2, document: d }));
  for (const patch of [
    { id: 'seller' },
    { label: 'اسم البائع' },
    { id: 'constructor' },
    { id: '9id' },
    { kind: 'bad' },
    { kind: ['text'] },
    { required: 1 },
    { value: '\n' },
  ]) {
    const v = sample();
    Object.assign(v.fields[1], patch);
    assert.throws(() => C.cleanProject(v));
  }
  d.fields.shift();
  assert.throws(() => C.importProject(C.project(d)));
});
test('20 | local source limits reject missing or too many clauses, overlong texts, illegal XML', () => {
  for (const sections of [
    [],
    Array.from({ length: 151 }, (_, i) => ({ id: 's' + i, text: 'س', title: 'ت' })),
  ])
    assert.throws(() => C.cleanProject({ ...sample(), sections }));
  const d = sample();
  for (const text of ['a'.repeat(30001), 'س\0', '\uFFFF', '\uD800', '{{city}}'.repeat(2501)]) {
    d.sections[0].text = text;
    assert.throws(() => C.cleanProject(d));
  }
});
test('21 | creating an empty template does not alter the original document or the static words', () => {
  const d = sample();
  d.partyRoles = { seller: { snapshot: { name: 'بيانات طرف اصطناعية' } } };
  const t = C.freshTemplate(d);
  assert(t.fields.every((f) => f.value === ''));
  assert.equal(t.ref, '');
  assert.deepEqual(t.sections, d.sections);
  assert.equal(t.sample, false);
  assert.equal(t.partyRoles, undefined, 'templates must not retain identity snapshots');
  assert.ok(d.partyRoles.seller.snapshot.name, 'template sanitization must not mutate the source draft');
  assert.ok(d.fields.every((f) => f.value));
});
test('22 | same-content commit is a no-op, stale writers cannot replace a head', () => {
  const d = sample(),
    r = C.commit(null, d, 0, 'creation', 100);
  assert.strictEqual(C.commit(r, d, 1), r);
  assert.throws(() => C.commit(r, d, 0), /STALE/);
  d.fields[0].value = 'تغيير';
  const next = C.commit(r, d, 1);
  assert.equal(r.rev, 1);
  assert.equal(next.rev, 2);
  assert.notEqual(r.doc.fields[0].value, next.doc.fields[0].value);
  assert.deepEqual(C.difference(r.doc, next.doc), ['اسم البائع']);
});
test('23 | latest thirty revisions are kept and a restore appends, never rewinds head', () => {
  let r = C.commit(null, sample(), 0);
  for (let i = 1; i <= 35; i++) {
    const d = C.clone(r.doc);
    d.ref = 'm-' + i;
    r = C.commit(r, d, r.rev);
  }
  assert.equal(r.history.length, 30);
  assert.equal(r.history[0].rev, 7);
  const old = C.clone(r.history[0].doc),
    s = C.commit(r, old, r.rev, 'restore');
  assert.equal(s.rev, 37);
  assert.equal(s.doc.ref, 'm-6');
  assert.equal(s.history.at(-2).doc.ref, 'm-35');
});
test('24 | export pin is deep-frozen, detached, revision-bound and yields deterministic ZIP bytes', () => {
  const r = C.commit(null, sample(), 0);
  assert.throws(() => C.snap(r, 2), /STALE/);
  const pin = C.snap(r, 1);
  assert.throws(() => {
    pin.view.sections[0].runs[0].text = 'أخرى';
  });
  const bytes = D.make(pin);
  assert.deepEqual([...bytes.slice(0, 4)], [80, 75, 3, 4]);
  r.doc.title = 'مختلف';
  assert.notEqual(pin.view.title, r.doc.title);
  assert.deepEqual(D.make(pin), bytes);
});
