'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const C = require('../src/core.js');
const T = require('../src/templates.js');
const Tree = require('../src/tree.js');
const D = require('../src/docx.js');
const G = require('../src/grammar.js');
const P = require('../src/parties.js');
const zlib = require('node:zlib');
const DI = require('../src/docx_import.js');
const BK = require('../src/backup.js');
const R = require('../src/reviewer.js');
const Session = require('../src/session.js');
globalThis.MatnCore = C;
require('../src/store.js');

// Minimal STORE/DEFLATE ZIP writer for building synthetic .docx fixtures.
function makeTestZip(entries, { deflate = false } = {}) {
  const enc = new TextEncoder();
  const local = [];
  const central = [];
  let offset = 0;
  const u16 = (v) => [v & 255, (v >>> 8) & 255];
  const u32 = (v) => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
  for (const [name, content] of Object.entries(entries)) {
    const nb = enc.encode(name);
    const rawDb = enc.encode(content);
    const db = deflate ? new Uint8Array(zlib.deflateRawSync(rawDb)) : rawDb;
    const method = deflate ? 8 : 0;
    const lh = new Uint8Array([
      ...u32(0x04034b50), ...u16(20), ...u16(0x800), ...u16(method), ...u16(0), ...u16(0),
      ...u32(0), ...u32(db.length), ...u32(rawDb.length), ...u16(nb.length), ...u16(0),
    ]);
    local.push(lh, nb, db);
    const ch = new Uint8Array([
      ...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0x800), ...u16(method), ...u16(0), ...u16(0),
      ...u32(0), ...u32(db.length), ...u32(rawDb.length), ...u16(nb.length), ...u16(0), ...u16(0),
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

test('46 | Protocol #5 desktop backup verifies SHA-256 integrity, rejects tampering, and restores exact counts/hashes', async () => {
  const store1 = await globalThis.MatnStore.create();
  const party = P.createParty({ kind: 'individual', name: 'نور الدين مكي', identifier: 'DZ-441' });
  await store1.saveParty(party);
  const tpl = await store1.saveTemplateVersion('قالب بيع احتياطي', T.sale());

  const sess = Session.create(store1, { delay: 10 });
  await sess.start(T.sale(), 'بداية');
  sess.edit((d) => {
    d.title = 'عقد بيع — نسخة مراجعة';
  }, 'تحديث عنوان');
  await sess.flush();
  const pin = C.snap(sess.record, sess.record.rev, D.layoutVersion);
  const docxHash = await BK.sha256Hex(D.make(pin));
  await sess.receipt(pin, 'docx', docxHash);
  await sess.approve(sess.record.rev, 'مراجع المكتب', 'سليم');

  const archive = await BK.buildWorkspaceBackup({
    drafts: await store1.all(),
    templates: await store1.templates(),
    parties: await store1.parties(),
    artifacts: await store1.artifacts(),
  });
  assert.deepEqual(
    [archive.counts.drafts, archive.counts.revisions, archive.counts.events, archive.counts.approvals, archive.counts.parties, archive.counts.templates, archive.counts.artifacts],
    [1, 2, 1, 1, 1, 1, 1],
  );

  // Tampering 1 character must fail SHA-256 verification
  const tampered = JSON.parse(JSON.stringify(archive));
  tampered.records.drafts[0].doc.title = 'عقد معدّل';
  await assert.rejects(() => BK.verifyWorkspaceBackup(tampered), /SHA-256|غير متطابقة/);

  // Exact restore into an isolated fresh store
  const verified = await BK.verifyWorkspaceBackup(JSON.stringify(archive));
  const store2 = await globalThis.MatnStore.create();
  await store2.restoreBackup(verified.payload, 'replace');
  const restoredDrafts = await store2.all();
  assert.equal(restoredDrafts.length, 1);
  assert.equal(restoredDrafts[0].rev, 2);
  assert.equal(restoredDrafts[0].events[0].sha256, docxHash);
  assert.equal(restoredDrafts[0].approvals.length, 1);
  assert.equal((await store2.parties()).length, 1);
  assert.equal((await store2.templates()).length, 1);
  assert.equal((await store2.artifacts()).length, 1);

  // Safe merge with conflicting local edits creates a separate copy without overwriting
  const localDraft = restoredDrafts[0];
  await store2.save(localDraft.id, { ...localDraft.doc, ref: 'MTN-LOCAL-MOD' }, localDraft.rev, 'تعديل محلي');
  const mergeRes = await store2.restoreBackup(verified.payload, 'merge');
  assert.equal(mergeRes.restoredDrafts, 1);
  assert.equal((await store2.all()).length, 2);
});

test('47 | C.source/readSource preserves {{ref.<sid>}} while rejecting {{ghost}}; DEFLATE DOCX preserves refs & fields', async () => {
  const d = C.cleanProject(T.sale());
  d.sections[0].text += ' طبقًا لأحكام {{ref.payment}}.';
  const src = C.source(d);
  assert.match(src, /\{\{ref\.payment\}\}/);
  const round = C.readSource(d, src);
  assert.deepEqual(round, d);
  assert.throws(() => C.readSource(d, '# بند\n{{ghost}}'));

  const pin = C.snap(C.commit(null, d, 0), 1);
  const docXml =
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' +
    '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>أطراف العقد</w:t></w:r></w:p>' +
    `<w:p><w:r><w:t>البائع ${d.fields[0].value} طبقًا لأحكام البند الرابع بعد المراجعة.</w:t></w:r></w:p>` +
    '</w:body></w:document>';
  const deflatedZip = makeTestZip({ 'word/document.xml': docXml }, { deflate: true });
  const parsed = await DI.parseDocx(deflatedZip);
  const diff = DI.diffAgainstDoc(d, parsed);
  assert(diff.diffs[0].preservedFields.includes('seller'));
  assert(diff.diffs[0].preservedFields.includes('ref.payment'));
  assert.match(diff.diffs[0].newText, /\{\{ref\.payment\}\}/);
  assert.doesNotThrow(() => DI.applyImportDiff(d, diff));
  assert.ok(pin.layoutVersion === 'matn-a4-v1');
});

test('48 | Protocol #2 multi-length boundary OOXML check (400-char name, decimal extremes, leap/max dates, bidi, anti-orphan)', async () => {
  const makeMultiLen = (clauseCount) => {
    const base = C.cleanProject(T.sale());
    base.ref = 'MTN-2026-AR/FR-99';
    base.fields.find((f) => f.id === 'seller').value = 'أ'.repeat(390) + ' B.S.';
    base.fields.find((f) => f.id === 'buyer').value = 'طرف مشتري ثانٍ ممتد الاسم للتجربة';
    base.fields.find((f) => f.id === 'price').value = '1234567890123.99';
    base.fields.find((f) => f.id === 'date').value = '2024-02-29';
    base.fields.find((f) => f.id === 'delivery').value = '9999-12-31';
    base.sections[0].text += '\nReference: REF-AR/FR-01 — البند التالي يوضح التفاصيل.';
    base.sections[1].text += ' الثمن {{price}} والتاريخ {{date}}.';
    while (base.sections.length > clauseCount) base.sections.pop();
    while (base.sections.length < clauseCount) {
      base.sections.push({
        id: 'extra_' + base.sections.length,
        title: 'بند إضافي ' + base.sections.length,
        text: 'قيمة العقد {{price}} وتاريخ {{date}} مع طرف {{seller}}.',
        align: 'justify',
      });
    }
    return base;
  };

  for (const len of [2, 12, 60]) {
    const d = makeMultiLen(len);
    assert.equal(C.valueCheck({ id: 'dmin', label: 't', kind: 'date', required: true, value: '0001-01-01' }).error, '');
    const assess = C.assess(d);
    assert.equal(assess.ready, true, `length=${len} failed: ${assess.errors.map((e) => e.message).join('; ')}`);
    const pin = C.snap(C.commit(null, d, 0), 1);
    const bytes = D.make(pin);
    const files = await DI.readZip(bytes);
    const docXml = new TextDecoder().decode(files.get('word/document.xml'));
    const ftrXml = new TextDecoder().decode(files.get('word/footer1.xml'));
    assert.match(docXml, /<w:keepNext\/><w:keepLines\/>/);
    assert.match(docXml, /<w:widowControl\/><w:bidi\/>/);
    assert.match(docXml, /<w:rtl\/>/);
    assert.match(docXml, /<w:lang w:val="fr-FR" w:bidi="ar-DZ"\/>/);
    assert.match(docXml, /<w:br\/>/);
    assert.match(docXml, /1\u202f234\u202f567\u202f890\u202f123,99 دج/);
    assert.match(docXml, /29 فيفري 2024/);
    assert.match(docXml, /MTN-2026-AR\/FR-99/);
    assert.match(ftrXml, /<w:fldSimple w:instr="PAGE">/);
  }
});

test('49 | M18 deleting template version leaves derived drafts intact', async () => {
  const store = await globalThis.MatnStore.create();
  const v1 = await store.saveTemplateVersion('إيجار تجريبي', T.rent());
  const sess = Session.create(store, { delay: 10 });
  await sess.start({ ...C.clone(v1.doc), ref: 'MTN-TPL-DEL' }, 'إنشاء', {
    templateMeta: { templateId: v1.id, familyId: v1.familyId, version: 1, title: v1.title },
  });
  await store.deleteTemplate(v1.id);
  assert.equal((await store.templates()).length, 0);
  const draft = await store.load(sess.record.id);
  assert.equal(draft.doc.sections.length, T.rent().sections.length);
  assert.equal(draft.meta.templateMeta.version, 1);
});

test('50 | M16 Tree range replacement across atomic chips preserves structure and NFC', () => {
  const t = Tree.parse('أقرّ **{{seller}}** بالبيع لصالح {{buyer}}.');
  const sellerIdx = 'أقرّ '.length;
  // Replace bold {{seller}} + ' بالبيع ' using insertText over range spanning chip
  const spanLen = sellerIdx + 1 + ' بالبيع'.length;
  const res = Tree.insertText(t, sellerIdx, spanLen, 'الطرف المذكور\r\nبموجب ا\u0654تفاق');
  const out = Tree.serialize(res.tree);
  assert.match(out, /^أقرّ \*\*الطرف المذكور\*\*\nبموجب .* لصالح \{\{buyer\}\}\.$/);
  assert(!out.includes('{{seller}}'));
  assert.equal(Tree.cleanHeading('عنوان\r\n  ا\u0654تفاق\tرقم\u0000 1'), 'عنوان أتفاق رقم 1');
});

test('51 | M20 Original vs Extract DOCX isolation, invalid copyRole rejection, and stalled job recovery', async () => {
  const store = await globalThis.MatnStore.create();
  const sess = Session.create(store, { delay: 10 });
  await sess.start(T.sale(), 'بداية');
  const pin1 = C.snap(sess.record, 1, D.layoutVersion);

  const stdBytesA = D.make(pin1);
  const stdBytesB = D.make(pin1, { copyRole: 'standard' });
  assert.equal(await BK.sha256Hex(stdBytesA), await BK.sha256Hex(stdBytesB));

  assert.throws(() => D.make(pin1, { copyRole: 'forged-copy' }), /غير مدعوم/);

  const origBytes = D.make(pin1, { copyRole: 'original' });
  const extBytes = D.make(pin1, { copyRole: 'extract' });
  const origHash = await BK.sha256Hex(origBytes);
  const extHash = await BK.sha256Hex(extBytes);
  assert.notEqual(origHash, extHash);

  const origFiles = await DI.readZip(origBytes);
  const extFiles = await DI.readZip(extBytes);
  const origXml = new TextDecoder().decode(origFiles.get('word/document.xml'));
  const extXml = new TextDecoder().decode(extFiles.get('word/document.xml'));
  assert.match(origXml, /نسخة أصلية للمراجعة/);
  assert.match(origXml, /w:right="1304"/);
  assert.match(extXml, /مستخرج مطابق للمراجعة/);
  assert.match(extXml, /w:right="1020"/);

  // Simulate stalled/failed job on rev 1, advance draft to rev 2, then recover pinned rev 1 cleanly!
  const jobOrig = await sess.beginExport(pin1, 'docx', 'original');
  const jobExt = await sess.beginExport(pin1, 'docx', 'extract');
  assert.equal((await store.pendingExportJobs()).length, 2);
  await store.failExportJob(jobOrig.id, 'انقطاع مؤقت');

  sess.edit((d) => {
    d.title = 'عنوان مراجعة ثانية';
  }, 'تحديث');
  await sess.flush();
  assert.equal(sess.record.rev, 2);

  // Recover from history rev 1 strictly
  const rec = await store.load(sess.record.id);
  const pinnedRev1 = rec.history.find((h) => h.rev === jobOrig.rev);
  const recoveredBytes = D.make(C.snap({ ...rec, rev: pinnedRev1.rev, doc: pinnedRev1.doc }, 1), {
    copyRole: jobOrig.copyRole,
  });
  const recoveredHash = await BK.sha256Hex(recoveredBytes);
  assert.equal(recoveredHash, origHash);

  await store.completeExportJob(jobOrig.id, recoveredHash);
  await store.completeExportJob(jobExt.id, extHash);
  assert.equal((await store.pendingExportJobs()).length, 0);

  const artifacts = await store.artifacts();
  assert.equal(artifacts.length, 2);
  const byRole = new Map(artifacts.map((a) => [a.copyRole, a.sha256]));
  assert.equal(byRole.get('original'), origHash);
  assert.equal(byRole.get('extract'), extHash);
});

test('52 | M25 offline reviewer never auto-applies, blocks unconfirmed sensitive edits, and preserves tokens', () => {
  const d = C.cleanProject(T.sale());
  d.sections[0].text = 'حضر  البائع {{seller}} في في {{date}} ؛لإبرام العقد مع {{buyer}} .';
  const groupSeller = P.createParty({
    kind: 'group',
    name: 'البائعون المتضامنون',
    members: [{ name: 'شريك أول' }, { name: 'شريك ثانٍ' }],
  });
  const report = R.analyze(d, { partyRoles: { seller: P.bindRole(groupSeller, 'seller', 'بائع') } });
  assert.equal(report.networkUsed, false);
  assert.equal(report.autoApplied, false);
  const kinds = new Set(report.suggestions.map((s) => s.kind));
  assert(kinds.has('punctuation'));
  assert(kinds.has('repetition'));
  assert(kinds.has('agreement'));

  // Rejecting / omitting decisions makes zero document changes
  const noOp = R.applySuggestions(d, report.suggestions, {}, {});
  assert.equal(noOp.appliedIds.length, 0);
  assert.deepEqual(noOp.doc, d);

  // Accepting a suggestion inside a sensitive clause without explicit confirmation must throw
  const punct = report.suggestions.find((s) => s.id === 'parties:punctuation');
  assert.equal(punct.sensitive, true);
  assert.throws(
    () => R.applySuggestions(d, report.suggestions, { [punct.id]: 'accept' }, {}),
    /قرار صريح/,
  );

  // Explicit confirmation succeeds and preserves every {{field}} token
  const applied = R.applySuggestions(
    d,
    [punct],
    { [punct.id]: 'accept' },
    { [punct.id]: true },
  );
  assert.equal(applied.appliedIds.length, 1);
  assert.match(applied.doc.sections[0].text, /\{\{seller\}\}.*\{\{date\}\}.*\{\{buyer\}\}\./);
  assert(!applied.doc.sections[0].text.includes('  '));
});

test('53 | M19 agreePhrase covers full Arabic agreement and missing condition fields error explicitly', () => {
  assert.equal(
    G.agreePhrase('seller', { gender: 'f', count: 'singular', definite: true }),
    'البائعة المذكورة المشار إليها',
  );
  assert.equal(
    G.agreePhrase('seller', { gender: 'm', count: 'dual', grammaticalCase: 'nom', definite: true }),
    'البائعان المذكوران المشار إليهما',
  );
  assert.equal(
    G.agreePhrase('buyer', { gender: 'm', count: 'plural', grammaticalCase: 'nom', definite: true }),
    'المشترون المذكورون المشار إليهم',
  );

  const d = C.cleanProject(T.sale());
  const res = G.applyRules(d, { purpose: { fieldId: 'deleted_field', op: 'filled', value: '' } });
  assert.equal(res.errors.length, 1);
  assert.match(res.errors[0].message, /حقل محذوف/);
  assert.equal(res.hiddenIds.length, 0);
});

test('54 | M20 backup preserves original/extract copyRole on receipts and artifacts', async () => {
  const store1 = await globalThis.MatnStore.create();
  const sess = Session.create(store1, { delay: 10 });
  await sess.start(T.sale(), 'بداية');
  const pin = C.snap(sess.record, 1, D.layoutVersion);
  const origHash = await BK.sha256Hex(D.make(pin, { copyRole: 'original' }));
  await sess.receipt(pin, 'docx', origHash, 'original');
  const archive = await BK.buildWorkspaceBackup({
    drafts: await store1.all(),
    templates: await store1.templates(),
    parties: await store1.parties(),
    artifacts: await store1.artifacts(),
  });
  const verified = await BK.verifyWorkspaceBackup(JSON.stringify(archive));
  assert.equal(verified.payload.records.drafts[0].events[0].copyRole, 'original');
  assert.equal(verified.payload.records.artifacts[0].copyRole, 'original');
});

test('55 | M25 replaces all repeated singular role mentions & M21 verifies footer/headers across copy profiles', async () => {
  const d = C.cleanProject(T.sale());
  d.sections[0].text = 'حضر البائع {{seller}} ووافق البائع على جميع الشروط.';
  const groupSeller = P.createParty({
    kind: 'group',
    name: 'شركاء البائع',
    members: [{ name: 'أ' }, { name: 'ب' }, { name: 'ج' }],
  });
  const report = R.analyze(d, { partyRoles: { seller: P.bindRole(groupSeller, 'seller', 'بائع') } });
  const agree = report.suggestions.find((s) => s.kind === 'agreement');
  assert(agree, 'agreement suggestion expected');
  const res = R.applySuggestions(d, [agree], { [agree.id]: 'accept' }, { [agree.id]: true });
  assert.equal(res.doc.sections[0].text, 'حضر البائعون {{seller}} ووافق البائعون على جميع الشروط.');

  // Also ensure Word footer + styles + copyRole banner isolation hold across all 3 profiles
  const pin = C.snap(C.commit(null, res.doc, 0), 1, D.layoutVersion);
  for (const role of ['standard', 'original', 'extract']) {
    const files = await DI.readZip(D.make(pin, { copyRole: role }));
    const ftrXml = new TextDecoder().decode(files.get('word/footer1.xml'));
    const stylesXml = new TextDecoder().decode(files.get('word/styles.xml'));
    assert.match(ftrXml, /<w:fldSimple w:instr="PAGE">/);
    assert.match(stylesXml, /<w:bidi\/>/);
    if (role === 'original') assert.match(ftrXml, /نسخة أصلية للمراجعة/);
    if (role === 'extract') assert.match(ftrXml, /مستخرج مطابق للمراجعة/);
  }
});

test('56 | M23 60-clause full pipeline (tree edit, grammar rules, assess, render, reviewer, DOCX) stays under 100ms', () => {
  const { performance } = require('node:perf_hooks');
  const base = T.sale();
  const d = { ...base, ref: 'MTN-PERF-60', fields: [], sections: [] };
  for (let i = 0; i < 10; i++) {
    const tag = 'p' + i + '_';
    for (const f of base.fields) d.fields.push({ ...f, id: tag + f.id, label: f.label + ' ' + i });
    for (const s of base.sections) {
      d.sections.push({ ...s, id: tag + s.id, title: s.title + ' ' + i, text: s.text.replaceAll('{{', '{{' + tag) });
    }
  }
  assert.equal(d.sections.length, 60);
  const t0 = performance.now();
  const treeRes = Tree.insertText(Tree.parse(d.sections[0].text), 0, 0, 'بند معدّل: ');
  d.sections[0].text = Tree.serialize(treeRes.tree);
  const rulesRes = G.applyRules(d, { p0_purpose: { fieldId: 'p0_seller', op: 'filled', value: '' } });
  const assess = C.assess(rulesRes.doc);
  assert.equal(assess.ready, true);
  const pin = C.snap(C.commit(null, rulesRes.doc, 0), 1, D.layoutVersion);
  const view = C.render(rulesRes.doc);
  assert.equal(view.sections.length, 60);
  const revReport = R.analyze(rulesRes.doc, {});
  assert.equal(revReport.networkUsed, false);
  const docxBytes = D.make(pin, { copyRole: 'original' });
  const elapsed = performance.now() - t0;
  assert(docxBytes.length > 50000);
  assert(elapsed < 100, `Expected full 60-clause pipeline under 100ms, took ${elapsed.toFixed(2)}ms`);
});

test('57 | M24 atomic replace restore preserves exportJobs & AES-256-GCM encrypted backup rejects wrong passphrase or tampering', async () => {
  const store1 = await globalThis.MatnStore.create();
  const sess = Session.create(store1, { delay: 10 });
  await sess.start(T.sale(), 'بداية');
  const pin = C.snap(sess.record, 1, D.layoutVersion);
  const job = await sess.beginExport(pin, 'docx', 'original');
  await store1.failExportJob(job.id, 'توقف اختباري');

  const archive = await BK.buildWorkspaceBackup({
    drafts: await store1.all(),
    templates: await store1.templates(),
    parties: await store1.parties(),
    artifacts: await store1.artifacts(),
    exportJobs: await store1.allExportJobs(),
  });
  assert.equal(archive.counts.exportJobs, 1);
  assert.equal(archive.counts.pendingJobs, 1);

  await assert.rejects(() => BK.encryptWorkspaceBackup(archive, 'short'), /8 محارف/);

  const encrypted = await BK.encryptWorkspaceBackup(archive, 'Matn-Passphrase-2026!');
  assert.equal(BK.isEncryptedBackup(encrypted), true);
  assert.equal(encrypted.cipher, 'AES-256-GCM');
  assert.equal(encrypted.kdf, 'PBKDF2-SHA256');

  // Wrong passphrase rejected
  await assert.rejects(() => BK.decryptWorkspaceBackup(encrypted, 'Wrong-Passphrase-2026!'), /تعذر فك تشفير/);

  // Tampered ciphertext rejected
  const tampered = { ...encrypted, ciphertext: 'A' + encrypted.ciphertext.slice(1) };
  await assert.rejects(() => BK.decryptWorkspaceBackup(tampered, 'Matn-Passphrase-2026!'), /تعذر فك تشفير/);

  // Valid decryption + atomic replace restore into clean store preserves drafts and pending exportJobs
  const verified = await BK.decryptWorkspaceBackup(JSON.stringify(encrypted), 'Matn-Passphrase-2026!');
  assert.equal(verified.summary.exportJobs, 1);

  const store2 = await globalThis.MatnStore.create();
  const res = await store2.restoreBackup(verified.payload, 'replace');
  assert.equal(res.mode, 'replace');
  assert.equal(res.restoredExportJobs, 1);
  const pending = await store2.pendingExportJobs();
  assert.equal(pending.length, 1);
  assert.equal(pending[0].copyRole, 'original');
  assert.equal(pending[0].status, 'failed');
});



