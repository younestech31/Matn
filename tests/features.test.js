'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const C = require('../src/core.js');
const T = require('../src/templates.js');
const Tree = require('../src/tree.js');
const D = require('../src/docx.js');
const G = require('../src/grammar.js');
const P = require('../src/parties.js');
const DI = require('../src/docx_import.js');
const Session = require('../src/session.js');
globalThis.MatnCore = C;
require('../src/store.js');

// Minimal STORE ZIP writer for building synthetic .docx fixtures with unsupported OOXML elements.
function makeTestZip(entries) {
  const enc = new TextEncoder();
  const local = [];
  const central = [];
  let offset = 0;
  const u16 = (v) => [v & 255, (v >>> 8) & 255];
  const u32 = (v) => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
  for (const [name, content] of Object.entries(entries)) {
    const nb = enc.encode(name);
    const db = enc.encode(content);
    const lh = new Uint8Array([
      ...u32(0x04034b50), ...u16(20), ...u16(0x800), ...u16(0), ...u16(0), ...u16(0),
      ...u32(0), ...u32(db.length), ...u32(db.length), ...u16(nb.length), ...u16(0),
    ]);
    local.push(lh, nb, db);
    const ch = new Uint8Array([
      ...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0x800), ...u16(0), ...u16(0), ...u16(0),
      ...u32(0), ...u32(db.length), ...u32(db.length), ...u16(nb.length), ...u16(0), ...u16(0),
      ...u16(0), ...u16(0), ...u32(0), ...u32(offset),
    ]);
    central.push(ch, nb);
    offset += lh.length + nb.length + db.length;
  }
  const centralLen = central.reduce((a, b) => a + b.length, 0);
  const eocd = new Uint8Array([
    ...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(Object.keys(entries).length),
    ...u16(Object.keys(entries).length), ...u32(centralLen), ...u32(offset), ...u16(0),
  ]);
  const all = [...local, ...central, eocd];
  const out = new Uint8Array(all.reduce((a, b) => a + b.length, 0));
  let pos = 0;
  for (const part of all) {
    out.set(part, pos);
    pos += part.length;
  }
  return out;
}

test('40 | M17 parties: identical names stay separate, 3 cases (individual/group/rep) work, snapshots stay immutable', async () => {
  const store = await globalThis.MatnStore.create();
  const p1 = P.createParty({ kind: 'individual', name: 'أحمد بن صالح', identifier: 'ID-1001', capacity: 'بائع' });
  const p2 = P.createParty({ kind: 'individual', name: 'أحمد بن صالح', identifier: 'ID-2002', capacity: 'مشترٍ' });
  await store.saveParty(p1);
  await store.saveParty(p2);

  const list = await store.parties();
  assert.equal(P.findByName(list, 'أحمد بن صالح').length, 2);
  assert.notEqual(p1.id, p2.id);

  const multi = P.createParty({
    kind: 'group',
    name: 'المالكون على الشيوع',
    members: [
      { name: 'كريم قاسم', share: '50%' },
      { name: 'نادية مراد', share: '50%' },
    ],
  });
  assert.match(P.formatSummary(multi), /كريم قاسم.*نادية مراد/);

  const rep = P.createParty({
    kind: 'entity',
    name: 'شركة المدار التجريبية',
    identifier: 'RC-99',
    representative: { name: 'ياسين بن علي', role: 'مسيّر', basis: 'محضر 03/2026' },
  });
  assert.match(P.formatSummary(rep), /يمثّله ياسين بن علي.*مسيّر.*محضر 03\/2026/);

  // Bind p1 (v1) to a draft, then update p1 to v2 in registry: draft snapshot remains v1!
  const sess = Session.create(store, { delay: 10 });
  await sess.start(T.sale(), 'إنشاء');
  const roleSnap = P.bindRole(p1, 'seller', 'بائع');
  sess.edit((d) => {
    d.fields[0].value = roleSnap.displayValue;
  }, 'ربط');
  await sess.updateMeta((meta) => ({ ...meta, partyRoles: { seller: roleSnap } }));

  const p1v2 = P.updateParty(p1, { name: 'أحمد بن صالح المعدّل', identifier: 'ID-1001-NEW' });
  await store.saveParty(p1v2);

  const reloaded = await store.load(sess.record.id);
  assert.equal(reloaded.meta.partyRoles.seller.partyVersion, 1);
  assert.equal(reloaded.meta.partyRoles.seller.snapshot.name, 'أحمد بن صالح');
  assert.match(reloaded.doc.fields[0].value, /أحمد بن صالح \(ID-1001\)/);
  assert.equal(P.isStaleRole(reloaded.meta.partyRoles.seller, p1v2), true);
});

test('41 | M18 template versioning: publishing v2 does not alter drafts from v1 and snapshots stay renderable', async () => {
  const store = await globalThis.MatnStore.create();
  const baseTpl = C.freshTemplate(T.sale());
  const v1 = await store.saveTemplateVersion('بيع نموذجي', baseTpl);
  assert.equal(v1.version, 1);

  const sess = Session.create(store, { delay: 10 });
  const draft1 = C.clone(v1.doc);
  draft1.ref = 'MTN-V1-001';
  await sess.start(draft1, 'من القالب v1', {
    templateMeta: { templateId: v1.id, familyId: v1.familyId, version: 1, title: v1.title },
  });

  // Publish v2 with modified clause title under the same familyId.
  const modifiedTpl = C.clone(baseTpl);
  modifiedTpl.sections[0].title = 'أطراف العقد (تحديث v2)';
  const v2 = await store.saveTemplateVersion('بيع نموذجي', modifiedTpl, v1.familyId);
  assert.equal(v2.version, 2);
  assert.equal(v2.familyId, v1.familyId);

  const allTpls = await store.templates();
  assert.equal(allTpls.length, 2);
  const oldDraft = await store.load(sess.record.id);
  assert.equal(oldDraft.doc.sections[0].title, 'أطراف العقد');
  assert.equal(oldDraft.meta.templateMeta.version, 1);
  assert.equal(C.render(oldDraft.history[0].doc).sections[0].title, 'أطراف العقد');
});

test('42 | M19 grammar inflection, count phrases, conditional clauses, and live cross-references', () => {
  assert.equal(G.inflect('seller', { gender: 'f', count: 'singular', definite: true }), 'البائعة');
  assert.equal(G.inflect('seller', { gender: 'm', count: 'dual', grammaticalCase: 'nom' }), 'بائعان');
  assert.equal(G.inflect('buyer', { gender: 'f', count: 'plural', definite: true }), 'المشتريات');
  assert.equal(G.countPhrase(1, { sg: 'بند', gender: 'm' }), 'بند واحد');
  assert.equal(G.countPhrase(2, { sg: 'بند', du: 'بندان' }), 'بندان');
  assert.equal(G.countPhrase(5, { sg: 'يوم', pl: 'أيام' }), '5 أيام');
  assert.equal(G.countPhrase(15, { sg: 'يوم', acc: 'يومًا' }), '15 يومًا');

  // Conditional section hiding dynamically shifts {{ref.<sid>}} numbering!
  const d = C.cleanProject(T.sale());
  // Add a reference from section 0 ("parties") to section 3 ("payment")
  d.sections[0].text += ' انظر {{ref.payment}}.';
  const rulesVisible = {}; // all visible -> payment is index 3 (البند الرابع)
  const resAll = G.applyRules(d, rulesVisible);
  assert.equal(resAll.errors.length, 0);
  assert.match(resAll.doc.sections[0].text, /انظر البند الرابع\./);

  // Hide section 1 ("purpose") when price > 99999999 (false for 12500000) -> payment shifts to index 2 (البند الثالث)
  const rulesHidden = { purpose: { fieldId: 'price', op: 'gt', value: '99999999' } };
  const resShifted = G.applyRules(d, rulesHidden);
  assert.deepEqual(resShifted.hiddenIds, ['purpose']);
  assert.equal(resShifted.errors.length, 0);
  assert.match(resShifted.doc.sections[0].text, /انظر البند الثالث\./);

  // Referencing a hidden section produces an explicit error.
  const badRules = { payment: { fieldId: 'price', op: 'gt', value: '99999999' } };
  const resErr = G.applyRules(d, badRules);
  assert.equal(resErr.errors.length, 1);
  assert.match(resErr.errors[0].message, /بند مخفي/);
});

test('43 | M20/M22 layoutVersion pinning, artifact deduplication, and immutable internal revision approvals', async () => {
  const store = await globalThis.MatnStore.create();
  const sess = Session.create(store, { delay: 10 });
  await sess.start(T.sale(), 'بداية');

  assert.throws(() => C.snap(sess.record, 1, 'matn-unknown-v99'), /غير مدعوم/);
  const pin = C.snap(sess.record, 1, D.layoutVersion);
  assert.equal(pin.layoutVersion, 'matn-a4-v1');
  assert.throws(() => D.make({ ...pin, layoutVersion: 'bad-layout' }), /غير مدعوم/);

  // Deduplicated artifact storage for same (rev, type, layoutVersion)
  await sess.receipt(pin, 'docx', 'abc123');
  await sess.receipt(pin, 'docx', 'abc123');
  const artifacts = await store.artifacts();
  assert.equal(artifacts.length, 1);
  assert.equal(artifacts[0].sha256, 'abc123');

  // Approve rev 1 internally (non-signature local review), forbid re-approval, edits open rev 2
  await sess.approve(1, 'مراجع تجريبي', 'موافق على الصياغة الأولية');
  await assert.rejects(() => sess.approve(1, 'مراجع آخر'), /معتمدة داخليًا بالفعل/);

  sess.edit((doc) => {
    doc.title = 'عقد بيع عقار — مراجعة لاحقة';
  }, 'تعديل بعد الاعتماد');
  await sess.flush();
  assert.equal(sess.record.rev, 2);
  assert.equal(sess.record.approvals.length, 1);
  assert.equal(sess.record.approvals[0].rev, 1);
});

test('44 | M24 Word DOCX import warns on unsupported elements and preserves active field bindings in diff', async () => {
  const d = C.cleanProject(T.sale());
  const pin = C.snap(C.commit(null, d, 0), 1);
  const ownBytes = D.make(pin);
  const parsedOwn = await DI.parseDocx(ownBytes);
  assert.equal(parsedOwn.warnings.length, 0);
  const selfDiff = DI.diffAgainstDoc(d, parsedOwn);
  assert.ok(selfDiff.diffs.some((x) => x.preservedFields.includes('seller')));

  // Synthetic DOCX containing unsupported table, footnote, and drawing while editing clause prose
  const docxXml =
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' +
    '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>أطراف العقد</w:t></w:r></w:p>' +
    '<w:p><w:r><w:t>تعديل منسّق لبيانات </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>سمير نوري</w:t></w:r><w:r><w:t> مع المشتري ليلى مراد في وهران.</w:t></w:r></w:p>' +
    '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>جدول مرفق</w:t></w:r></w:p></w:tc></w:tr></w:tbl>' +
    '<w:p><w:r><w:footnoteReference w:id="1"/><w:drawing/></w:r></w:p>' +
    '</w:body></w:document>';
  const zipBytes = makeTestZip({ 'word/document.xml': docxXml, 'word/footnotes.xml': '<w:footnotes/>' });
  const parsedCustom = await DI.parseDocx(zipBytes);
  const codes = new Set(parsedCustom.warnings.map((w) => w.code));
  assert(codes.has('table'));
  assert(codes.has('footnote'));
  assert(codes.has('drawing'));
  assert(codes.has('extra_parts'));

  const diff = DI.diffAgainstDoc(d, parsedCustom);
  const first = diff.diffs[0];
  assert.equal(first.status, 'modified');
  assert(first.preservedFields.includes('seller'));
  assert(first.preservedFields.includes('buyer'));
  assert.match(first.newText, /\{\{seller\}\}/);

  const updated = DI.applyImportDiff(d, diff);
  assert.match(updated.sections[0].text, /\{\{seller\}\}/);
});

test('45 | M16+M19 tree transactions keep ref.<sectionId> cross-reference tokens atomic', () => {
  const src = 'يخضع هذا الالتزام لأحكام {{ref.payment}} أعلاه.';
  const tree = Tree.parse(src);
  const startRef = 'يخضع هذا الالتزام لأحكام '.length;
  const bolded = Tree.toggleBold(tree, startRef, startRef + 1);
  assert.equal(Tree.serialize(bolded.tree), 'يخضع هذا الالتزام لأحكام **{{ref.payment}}** أعلاه.');

  const deleted = Tree.deleteRange(bolded.tree, startRef + 1, startRef + 1, 'backward');
  assert.equal(Tree.serialize(deleted.tree), 'يخضع هذا الالتزام لأحكام  أعلاه.');
});
