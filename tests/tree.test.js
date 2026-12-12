'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const Tree = require('../src/tree.js');
const C = require('../src/core.js');
const T = require('../src/templates.js');
const D = require('../src/docx.js');
const Engine = require('../src/session.js');
globalThis.MatnCore = C;
require('../src/store.js');

test('33 | tree parse and serialize round-trip mixed Arabic/French, bold spans, fields, and multiline bold', () => {
  const src = 'حضر **{{seller}}** في Ville d\'Alger.\nتحديد **{{price}} دج** فقط.';
  const tree = Tree.parse(src);
  assert.equal(tree.type, 'section');
  assert.equal(tree.children.length, 2);
  assert.equal(Tree.serialize(tree), src);

  // Bold spanning a newline stays balanced per paragraph instead of leaving dangling markers.
  const cross = Tree.parse('**سطر أول\nسطر ثان**');
  assert.equal(Tree.serialize(cross), '**سطر أول**\n**سطر ثان**');
  assert.equal(cross.children[0].children[0].bold, true);
  assert.equal(cross.children[1].children[0].bold, true);
});

test('34 | toggleBold handles mixed Arabic/French and atomic fields cleanly without empty markers', () => {
  const initial = 'عقد Contrat بين {{seller}} و{{buyer}}.';
  const tree = Tree.parse(initial);

  // Collapsed selection is a no-op.
  const noop = Tree.toggleBold(tree, 4, 4);
  assert.equal(noop.changed, false);
  assert.equal(Tree.serialize(noop.tree), initial);

  // Bold across "Contrat بين {{seller}}"
  const start = initial.indexOf('Contrat');
  // In tree offsets, each {{fieldId}} counts as 1 atomic unit.
  const afterSeller = 'عقد Contrat بين '.length + 1;
  const res1 = Tree.toggleBold(tree, start, afterSeller);
  assert.equal(res1.changed, true);
  assert.equal(Tree.serialize(res1.tree), 'عقد **Contrat بين {{seller}}** و{{buyer}}.');

  // Repeating toggleBold on the same selection removes bold cleanly without leaving ****.
  const res2 = Tree.toggleBold(res1.tree, start, afterSeller);
  assert.equal(res2.changed, true);
  assert.equal(Tree.serialize(res2.tree), initial);
});

test('35 | deleteRange removes atomic field nodes in one step and merges paragraphs cleanly', () => {
  const src = 'البائع {{seller}} هنا\nالمشتري {{buyer}} هناك';
  const tree = Tree.parse(src);

  // Delete {{seller}} backward from immediately after the atomic node.
  const posAfterSeller = 'البائع '.length + 1;
  const delBack = Tree.deleteRange(tree, posAfterSeller, posAfterSeller, 'backward');
  assert.equal(delBack.changed, true);
  assert.equal(delBack.from, 'البائع '.length);
  assert.equal(Tree.serialize(delBack.tree), 'البائع  هنا\nالمشتري {{buyer}} هناك');

  // Delete {{buyer}} forward from immediately before the atomic node (remember {{seller}} is 1 unit in tree).
  const line1Len = 'البائع '.length + 1 + ' هنا'.length;
  const posBeforeBuyer = line1Len + 1 + 'المشتري '.length;
  const delFwd = Tree.deleteRange(tree, posBeforeBuyer, posBeforeBuyer, 'forward');
  assert.equal(delFwd.changed, true);
  assert.equal(delFwd.from, posBeforeBuyer);
  assert.equal(Tree.serialize(delFwd.tree), 'البائع {{seller}} هنا\nالمشتري  هناك');

  // Delete selection crossing newline merges paragraphs.
  const merged = Tree.deleteRange(tree, line1Len, line1Len + 1, 'forward');
  assert.equal(merged.tree.children.length, 1);
  assert.equal(Tree.serialize(merged.tree), 'البائع {{seller}} هناالمشتري {{buyer}} هناك');
});

test('36 | insertFragment keeps active field keys, drops unknown keys, and preserves copy/cut plain text', () => {
  const src = 'حضر **{{seller}}** في {{city}}.';
  const tree = Tree.parse(src);
  // Slice "**{{seller}}** في {{city}}" -> from offset of {{seller}} to end before "."
  const from = 'حضر '.length;
  const to = Tree.length(tree) - 1;
  const frag = Tree.slice(tree, from, to);

  assert.equal(
    Tree.slicePlain(frag, (k) => (k === 'seller' ? 'مختار' : 'وهران')),
    'مختار في وهران',
  );

  // Cut and paste into a section where only `seller` is allowed (`city` stripped).
  const target = Tree.parse('نص البند: ');
  const allowed = new Set(['seller']);
  const pasted = Tree.insertFragment(target, Tree.length(target), Tree.length(target), frag, allowed);
  assert.equal(Tree.serialize(pasted.tree), 'نص البند: **{{seller}}** في ');
});

test('37 | insertText, insertField, and cleanHeading sanitize illegal XML/control characters and CRLF/tabs', () => {
  // Inserting text at end of a bold run inherits bold on first line, resets after newline, strips invalid XML chars, keeps valid astral chars.
  const boldBase = Tree.parse('**عنوان**');
  const insertedBold = Tree.insertText(
    boldBase,
    Tree.length(boldBase),
    Tree.length(boldBase),
    ' نص\t1\r\nسطر\u0000\uD800\uFFFF2🏠',
  );
  assert.equal(Tree.serialize(insertedBold.tree), '**عنوان نص 1**\nسطر2🏠');

  // Inserting after trailing non-bold space stays non-bold.
  const plainTail = Tree.parse('**عنوان** ');
  const insertedPlain = Tree.insertText(plainTail, Tree.length(plainTail), Tree.length(plainTail), 'نص');
  assert.equal(Tree.serialize(insertedPlain.tree), '**عنوان** نص');

  // Inserting field inside bold text inherits bold cleanly.
  const withField = Tree.insertField(Tree.parse('**مبلغ**'), 2, 2, 'price');
  assert.equal(Tree.serialize(withField.tree), '**مب{{price}}لغ**');

  // Heading sanitization collapses newlines, tabs, multiple spaces, and normalizes NFC.
  assert.equal(Tree.cleanHeading('البند\tالأول\r\n  Section\u0000 ا\u0654 '), 'البند الأول Section أ ');
});

test('38 | MatnTree transactions remain valid under MatnCore cleanProject, assess, snap, and DOCX export', () => {
  const d = C.cleanProject(T.sale());
  const sec = d.sections[0];
  let tree = Tree.parse(sec.text);

  // Format part of section 0 bold, insert a valid French/Arabic clarification, and delete the trailing period.
  const end = Tree.length(tree);
  tree = Tree.insertText(tree, end, end, ' (نسخة محدثة Version B)').tree;
  tree = Tree.toggleBold(tree, 0, 10).tree;
  sec.text = Tree.serialize(tree);
  sec.title = Tree.cleanHeading(sec.title + '\nالفرع A');

  const cleaned = C.cleanProject(d);
  const assessment = C.assess(cleaned);
  assert.equal(assessment.ready, true);
  assert.equal(assessment.errors.length, 0);

  const rec = C.commit(null, cleaned, 0);
  const pin = C.snap(rec, rec.rev);
  const bytes = D.make(pin);
  assert.deepEqual([...bytes.slice(0, 4)], [80, 75, 3, 4]);
});

test('39 | MatnSession edit and rewind undo/redo preserve tree-edited sections and field bindings cleanly', async () => {
  const db = await globalThis.MatnStore.create();
  const s = Engine.create(db, { delay: 10 });
  await s.start(T.sale());
  const initialText = s.doc.sections[0].text;

  // Edit 1: bold toggle via tree transaction.
  const t1 = Tree.toggleBold(Tree.parse(initialText), 0, 8);
  s.edit((doc) => {
    doc.sections[0].text = Tree.serialize(t1.tree);
  }, 'عريض');

  // Edit 2 (different group so no merge): insert French/Arabic text + atomic field.
  const t2 = Tree.insertText(t1.tree, Tree.length(t1.tree), Tree.length(t1.tree), ' — Annexe');
  const t3 = Tree.insertField(t2.tree, Tree.length(t2.tree), Tree.length(t2.tree), 'city');
  s.edit((doc) => {
    doc.sections[0].text = Tree.serialize(t3.tree);
  }, 'إضافة نص وحقل', 'sec0.append');

  assert.notEqual(s.doc.sections[0].text, initialText);
  assert.equal(C.assess(s.doc).ready, true);

  assert.equal(s.rewind(false), true);
  assert.equal(s.doc.sections[0].text, Tree.serialize(t1.tree));

  assert.equal(s.rewind(false), true);
  assert.equal(s.doc.sections[0].text, initialText);

  assert.equal(s.rewind(true), true);
  assert.equal(s.doc.sections[0].text, Tree.serialize(t1.tree));
});
