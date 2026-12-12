/* Isolated Node microbenchmark. No editing UI, I/O, storage or subprocess timing. */
'use strict';
const C = require('../src/core.js');
const T = require('../src/templates.js');
const Tree = require('../src/tree.js');
const Word = require('../src/docx.js');
const Session = require('../src/session.js');
const G = require('../src/grammar.js');
const R = require('../src/reviewer.js');
globalThis.MatnCore = C;
require('../src/store.js');
const { performance } = require('node:perf_hooks');
const { strict: assert } = require('node:assert');
function dataset(repeats) {
  const src = T.sale(),
    d = { ...src, fields: [], sections: [] };
  for (let n = 0; n < repeats; n++) {
    const tag = 'b' + n + '.';
    for (const f of src.fields) d.fields.push({ ...f, id: tag + f.id, label: f.label + ' ' + (n + 1) });
    for (const s of src.sections)
      d.sections.push({
        ...s,
        id: tag + s.id,
        title: s.title + ' ' + (n + 1),
        text: s.text.replaceAll('{{', '{{' + tag),
      });
  }
  return d;
}
const iterations = 100,
  warmups = 10;
function summarize(samples) {
  samples.sort((a, b) => a - b);
  const quantile = (p) => Number(samples[Math.max(0, Math.ceil(p * samples.length) - 1)].toFixed(3));
  return {
    min: Number(samples[0].toFixed(3)),
    median: quantile(0.5),
    p75: quantile(0.75),
    p95: quantile(0.95),
    p99: quantile(0.99),
    max: Number(samples[samples.length - 1].toFixed(3)),
  };
}
function measure(fn) {
  const samples = [];
  for (let k = -warmups; k < iterations; k++) {
    const start = performance.now();
    fn();
    const ms = performance.now() - start;
    if (k >= 0) samples.push(ms);
  }
  return summarize(samples);
}
async function measureAsync(fn) {
  const samples = [];
  for (let k = -warmups; k < iterations; k++) {
    const start = performance.now();
    await fn(k);
    const ms = performance.now() - start;
    if (k >= 0) samples.push(ms);
  }
  return summarize(samples);
}
async function bench(n) {
  const d = dataset(n),
    rec = C.commit(null, d, 0, 'test', 0),
    pin = C.snap(rec, 1),
    uses = C.listSlots(d);
  const map = new Map(d.fields.map((f) => [f.id, f.value]));
  const entries = uses.map((o) => ({ key: o.key, value: map.get(o.key) }));
  assert(C.assess(d).ready);
  assert(C.reconcile(d, entries).ok);

  const db = await globalThis.MatnStore.create();
  const sess = Session.create(db, { delay: 1000 });
  await sess.start(d, 'bench');

  const treeInputToRender = measure(() => {
    const t0 = Tree.parse(d.sections[0].text);
    const t1 = Tree.insertText(t0, 0, 0, 'تعديل ');
    const t2 = Tree.toggleBold(t1.tree, 0, 5);
    const text = Tree.serialize(t2.tree);
    C.marked(d, { ...d.sections[0], text });
  });

  const localSave = await measureAsync(async (k) => {
    sess.edit((doc) => {
      doc.ref = 'BENCH-' + k;
    }, 'bench-edit');
    await sess.flush();
  });

  return {
    sections: d.sections.length,
    fields: d.fields.length,
    slots: uses.length,
    docxBytes: Word.make(pin).length,
    treeInputToRender,
    localSave,
    normalizeCheckRender: measure(() => {
      const v = C.cleanProject(d);
      C.assess(v);
      C.render(v);
    }),
    applyRulesAndAssess: measure(() => {
      const res = G.applyRules(d, {});
      C.assess(res.doc);
    }),
    linguistAnalyze: measure(() => R.analyze(d, {})),
    resolveBatch: measure(() => C.reconcile(d, entries)),
    emitDocx: measure(() => Word.make(pin)),
  };
}
(async () => {
  const results = [];
  for (const n of [1, 10, 25]) results.push(await bench(n));
  console.log(
    JSON.stringify(
      {
        unit: 'ms',
        note: 'Single isolated Node run (full distribution). No DOM/browser layout, Word app or network.',
        iterations,
        warmups,
        node: process.version,
        results,
      },
      null,
      2,
    ),
  );
})();
