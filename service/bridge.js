/* Private local CLI boundary. Same core and OOXML renderer as the HTML editor.
   Reads a JSON object from stdin and writes a data-only JSON object to stdout. */
'use strict';
const fs = require('node:fs');
const C = require('./vendor/core.js');
const Word = require('./vendor/docx.js');
function invoke(request) {
  let d = C.importProject(request.project);
  if (request.op === 'bind') {
    const r = C.reconcile(d, request.entries, request.clear);
    if (!r.ok)
      return {
        error: r.conflicts.length ? 'CONFLICT' : 'INVALID_VALUE',
        details: { keys: r.conflicts.map((x) => x.key), invalid: r.errors.length },
      };
    d = r.doc;
  }
  const a = C.assess(d);
  if (request.op === 'render') {
    if (!a.ready) return { error: 'NOT_READY' };
    const pin = C.snap({ doc: d, id: request.draft, rev: request.rev, time: 0 }, request.rev);
    return { bytes: Buffer.from(Word.make(pin)).toString('base64') };
  }
  return { project: C.project(d), ready: a.ready, errorCount: a.errors.length, noteCount: a.notes.length };
}
try {
  const data = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(invoke(data)));
} catch {
  process.stdout.write(JSON.stringify({ error: 'INVALID_PROJECT' }));
}
