'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const C = require('../src/core.js');
const T = require('../src/templates.js');
const Engine = require('../src/session.js');
globalThis.MatnCore = C;
require('../src/store.js');
const base = () => globalThis.MatnStore.create();
const stamp = (s, t, g = '') =>
  s.edit(
    (d) => {
      d.title = t;
    },
    'title',
    g,
  );
const tick = (ms) => new Promise((res) => setTimeout(res, ms));
test('25 | no IndexedDB -> honest volatile state; a diff persists, no-op saves do not diverge', async () => {
  const db = await base();
  assert.equal(db.persistent, false);
  const s = Engine.create(db);
  await s.start(T.sale());
  assert.equal(s.info().rev, 1);
  stamp(s, 'مسودة تجريبية');
  await s.flush();
  await s.flush();
  assert.equal(s.info().rev, 2);
  const r = await db.load(s.record.id);
  assert.deepEqual(s.doc, r.doc);
  assert.equal(r.history.length, 2);
});
test('26 | pending requests serialize; edits while a save is in flight cannot go missing', async () => {
  const db = await base();
  let release;
  const waiting = new Promise((r) => (release = r));
  const calls = [];
  const delayed = {
    ...db,
    save: async (...args) => {
      calls.push(args[2]);
      if (args[2] === 1) await waiting;
      return db.save(...args);
    },
  };
  const s = Engine.create(delayed, { delay: 10 });
  await s.start(T.sale());
  stamp(s, 'أ');
  const a = s.flush();
  assert(s.info().saving);
  stamp(s, 'ب');
  const b = s.flush();
  release();
  await Promise.all([a, b]);
  assert.deepEqual(calls, [0, 1, 2]);
  assert.equal((await db.load(s.record.id)).doc.title, 'ب');
  assert.equal(s.info().dirty, false);
});
test('27 | independent sessions: stale edit refused, latest data kept, local work can fork', async () => {
  const db = await base(),
    a = Engine.create(db),
    b = Engine.create(db);
  await a.start(T.sale());
  b.open(await db.load(a.record.id));
  stamp(a, 'نسخة ألف');
  await a.flush();
  stamp(b, 'نسخة باء');
  await assert.rejects(b.flush(), /STALE/);
  assert(b.info().dirty && b.info().stale);
  assert.equal((await db.load(a.record.id)).doc.title, 'نسخة ألف');
  await b.start(b.doc, 'fork');
  assert.notEqual(a.record.id, b.record.id);
  assert.equal(b.doc.title, 'نسخة باء');
  assert.equal((await db.all()).length, 2);
});
test('28 | grouped keyboard edits: undo, redo, branching undo and no extra revision', async () => {
  const db = await base(),
    s = Engine.create(db);
  await s.start(T.sale());
  const first = s.doc.title;
  stamp(s, 'A', 'a');
  stamp(s, 'AB', 'a');
  s.rewind();
  assert.equal(s.doc.title, first);
  await s.flush();
  assert.equal(s.record.rev, 1);
  s.rewind(true);
  assert.equal(s.doc.title, 'AB');
  s.rewind();
  stamp(s, 'C');
  assert.equal(s.info().canRedo, false);
  await s.flush();
  assert.equal(s.record.rev, 2);
});
test('29 | stale receipts do not get mixed into a newer revision; latest 60 receipts survive', async () => {
  const db = await base(),
    s = Engine.create(db);
  await s.start(T.sale());
  const old = C.snap(s.record, 1);
  stamp(s, 'جديد');
  await s.flush();
  await assert.rejects(s.receipt(old, 'docx'));
  const pin = C.snap(s.record, 2);
  for (let i = 0; i < 61; i++) await s.receipt(pin, i % 2 ? 'print' : 'docx');
  assert.equal(s.record.events.length, 60);
  assert(s.record.events.every((v) => v.rev === 2));
  assert.equal(s.record.rev, 2);
  assert.equal(s.record.history.length, 2);

  // A job is bound to its pinned revision even if another tab advances the draft before delivery.
  const jobPin = C.snap(s.record, 2);
  const job = await s.beginExport(jobPin, 'docx', 'standard');
  stamp(s, 'أحدث');
  await s.flush();
  await s.receipt(jobPin, 'docx', 'deadbeef', 'standard', job.id);
  assert.equal(s.record.rev, 3);
  assert(s.record.events.every((event) => event.rev === 2));
  assert.equal((await db.pendingExportJobs()).length, 0);
  assert((await db.artifacts()).some((artifact) => artifact.id === job.id && artifact.sha256 === 'deadbeef'));
});
test('30 | refused writes keep dirty state and can be retried without overwriting old content', async () => {
  const db = await base();
  let fail = false;
  const s = Engine.create({
    ...db,
    save: async (...args) => {
      if (fail) throw new Error('disk full');
      return db.save(...args);
    },
  });
  await s.start(T.sale());
  const first = s.doc.title;
  stamp(s, 'مؤقت');
  fail = true;
  await assert.rejects(s.flush(), /disk full/);
  assert(s.info().dirty);
  assert.equal((await db.load(s.record.id)).doc.title, first);
  fail = false;
  await s.flush();
  assert(!s.info().dirty);
  assert.equal(s.record.rev, 2);
});
test('31 | debounced save commits final text, not every keystroke', async () => {
  const db = await base(),
    s = Engine.create(db, { delay: 18 });
  await s.start(T.sale());
  stamp(s, 'ن');
  stamp(s, 'نص');
  stamp(s, 'نصي');
  await tick(60);
  assert.equal(s.record.rev, 2);
  assert.equal(s.record.doc.title, 'نصي');
});
test('32 | saved templates contain no field values and do not share mutable references', async () => {
  const db = await base(),
    d = T.sale();
  const t = await db.addTemplate('قالب', d);
  d.fields[0].label = 'جديد';
  assert(t.doc.fields.every((x) => !x.value));
  assert.equal(t.doc.fields[0].label, 'اسم البائع');
  assert.equal((await db.templates()).length, 1);
  assert.equal((await db.all()).length, 0);
});
