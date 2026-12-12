/* Isolated Node microbenchmark. No editing UI, I/O, storage or subprocess timing. */
'use strict';
const C = require('../src/core.js');
const T = require('../src/templates.js');
const Word = require('../src/docx.js');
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
function measure(fn) {
  const samples = [];
  for (let k = -warmups; k < iterations; k++) {
    const start = performance.now();
    fn();
    const ms = performance.now() - start;
    if (k >= 0) samples.push(ms);
  }
  samples.sort((a, b) => a - b);
  const quantile = (p) => Number(samples[Math.ceil(p * iterations) - 1].toFixed(3));
  return { median: quantile(0.5), p95: quantile(0.95) };
}
function bench(n) {
  const d = dataset(n),
    rec = C.commit(null, d, 0, 'test', 0),
    pin = C.snap(rec, 1),
    uses = C.listSlots(d);
  const map = new Map(d.fields.map((f) => [f.id, f.value]));
  const entries = uses.map((o) => ({ key: o.key, value: map.get(o.key) }));
  assert(C.assess(d).ready);
  assert(C.reconcile(d, entries).ok);
  return {
    sections: d.sections.length,
    fields: d.fields.length,
    slots: uses.length,
    docxBytes: Word.make(pin).length,
    normalizeCheckRender: measure(() => {
      const v = C.cleanProject(d);
      C.assess(v);
      C.render(v);
    }),
    resolveBatch: measure(() => C.reconcile(d, entries)),
    emitDocx: measure(() => Word.make(pin)),
  };
}
console.log(
  JSON.stringify(
    {
      unit: 'ms',
      note: 'Single isolated run. No network, editing UI, storage, Word or printing. Not an SLA or comparison with the sample site.',
      iterations,
      warmups,
      node: process.version,
      results: [1, 10, 25].map(bench),
    },
    null,
    2,
  ),
);
