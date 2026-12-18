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
const DM = require('../src/domain.js');
globalThis.MatnCore = C;
globalThis.MatnGrammar = G;
globalThis.MatnDomain = DM;
require('../src/store.js');
const SA = require('../src/storage_adapter.js');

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
  assert.equal(jobOrig.sourceDoc.title, sess.record.doc.title);
  assert.equal(jobOrig.sourceTime, sess.record.time);
  assert.equal((await store.pendingExportJobs()).length, 2);
  await store.failExportJob(jobOrig.id, 'انقطاع مؤقت');

  sess.edit((d) => {
    d.title = 'عنوان مراجعة ثانية';
  }, 'تحديث');
  await sess.flush();
  for (let i = 0; i < 30; i++) {
    sess.edit((d) => {
      d.title = `مراجعة لاحقة ${i + 1}`;
    }, `تحديث ${i + 1}`);
    await sess.flush();
  }
  assert.equal(sess.record.rev, 32);

  // The 30-revision history window has dropped rev 1; the pending job still pins its source.
  const rec = await store.load(sess.record.id);
  assert.equal(rec.history.some((h) => h.rev === jobOrig.rev), false);
  const recoveredRecord = {
    ...rec,
    rev: jobOrig.rev,
    time: jobOrig.startedAt,
    meta: jobOrig.sourceMeta,
    doc: jobOrig.sourceDoc,
  };
  const recoveredBytes = D.make(C.snap(recoveredRecord, jobOrig.rev), {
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
  const customPin = DM.snapshotRoleView(sess.record, 'REFERENCE_COPY', D.layoutVersion).pin;
  const customHash = await BK.sha256Hex(D.make(customPin, { copyRole: 'standard', masterStyle: customPin.masterStyle }));
  await sess.receipt(customPin, 'docx', customHash, 'standard');
  const archive = await BK.buildWorkspaceBackup({
    drafts: await store1.all(),
    templates: await store1.templates(),
    parties: await store1.parties(),
    artifacts: await store1.artifacts(),
  });
  const verified = await BK.verifyWorkspaceBackup(JSON.stringify(archive));
  const events = verified.payload.records.drafts[0].events;
  assert(events.some((event) => event.copyRole === 'original'));
  assert(events.some((event) => event.copyRole === 'standard' && event.documentRole === 'REFERENCE_COPY'));
  assert.notEqual(verified.payload.records.artifacts[0].id, verified.payload.records.artifacts[1].id);
  assert(verified.payload.records.artifacts.some((artifact) => artifact.documentRole === 'REFERENCE_COPY'));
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
  const job = await sess.beginExport(pin, 'docx', 'standard', { documentRole: 'REFERENCE_COPY' });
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
  const firstCipherChar = encrypted.ciphertext[0] === 'A' ? 'B' : 'A';
  const tampered = { ...encrypted, ciphertext: firstCipherChar + encrypted.ciphertext.slice(1) };
  await assert.rejects(() => BK.decryptWorkspaceBackup(tampered, 'Matn-Passphrase-2026!'), /تعذر فك تشفير/);

  // Valid decryption + atomic replace restore into clean store preserves drafts and pending exportJobs
  const verified = await BK.decryptWorkspaceBackup(JSON.stringify(encrypted), 'Matn-Passphrase-2026!');
  assert.equal(verified.summary.exportJobs, 1);
  assert.equal(verified.payload.records.exportJobs[0].documentRole, 'REFERENCE_COPY');

  const store2 = await globalThis.MatnStore.create();
  const res = await store2.restoreBackup(verified.payload, 'replace');
  assert.equal(res.mode, 'replace');
  assert.equal(res.restoredExportJobs, 1);
  const pending = await store2.pendingExportJobs();
  assert.equal(pending.length, 1);
  assert.equal(pending[0].copyRole, 'standard');
  assert.equal(pending[0].status, 'failed');
});

test('58 | W1 + N9 JSON-only contract type registration works without code changes & effectiveVariables varies by documentRole', () => {
  const catalogBefore = DM.listContractTypes();
  assert(catalogBefore.length >= 7);
  assert.equal(DM.listDocumentRoles().length, 15);

  // N9: roleOverrides switches area requirement across ORIGINAL vs SIMPLE_COPY, and price redact on EXTRACT
  const origArea = DM.effectiveVariables('sale_real_estate', 'ORIGINAL').find((v) => v.key === 'area');
  const simpArea = DM.effectiveVariables('sale_real_estate', 'SIMPLE_COPY').find((v) => v.key === 'area');
  const extPrice = DM.effectiveVariables('sale_real_estate', 'EXTRACT').find((v) => v.key === 'price');
  assert.equal(origArea.required, true);
  assert.equal(simpArea.required, false);
  assert.equal(extPrice.required, false);
  assert.equal(extPrice.redact, true);

  // W1: add brand-new contract type purely from JSON payload
  const reg = DM.registerContractTypeJson({
    contractType: {
      contractTypeId: 'power_of_attorney_test',
      title: 'وكالة خاصة تجريبية',
      defaultTitle: 'عقد وكالة خاصة تجريبية',
      tariffClass: 'TARIFF_FIXED_02',
      deadlines: { editToDepositDays: 15, depositToPublishDays: 0, notice: 'إيداع التسجيل خلال 15 يومًا' },
      requiredDocuments: ['بطاقة تعريف وطنية'],
      clauseCodes: ['POA_TEST.MANDATE'],
    },
    clauses: [
      {
        clauseCode: 'POA_TEST.MANDATE',
        sectionId: 'mandate',
        title: 'التوكيل',
        text: 'وكّل {{principal}} السيد {{agent}} بمبلغ ضمان {{guarantee}} دج.',
        align: 'right',
        variables: ['principal', 'agent', 'guarantee'],
      },
    ],
    variables: [
      { key: 'principal', label: 'الموكّل', kind: 'person', group: 'الأطراف', required: true },
      { key: 'agent', label: 'الوكيل', kind: 'person', group: 'الأطراف', required: true },
      {
        key: 'guarantee',
        label: 'مبلغ الضمان',
        kind: 'money',
        group: 'المالية',
        required: true,
        roleOverrides: { EXTRACT: { required: false, redact: true } },
      },
    ],
  });
  assert.equal(reg.contractTypeId, 'power_of_attorney_test');
  const draft = DM.buildDraftFromType('power_of_attorney_test', 'ORIGINAL');
  assert.equal(draft.contractTypeId, 'power_of_attorney_test');
  assert.equal(draft.sections[0].clauseCode, 'POA_TEST.MANDATE');
  assert.equal(draft.fields.length, 3);
  assert.equal(C.project(draft).document.contractTypeId, 'power_of_attorney_test');
});

test('59 | W2 non-destructive v1 -> v2 template upgrade preserves all edited clauses and adds only new clauses', async () => {
  const store = await globalThis.MatnStore.create();
  const baseV1 = DM.buildDraftFromType('sale_real_estate', 'ORIGINAL');
  baseV1.title = 'عقد بيع محرر على الإصدار 1';
  baseV1.ref = 'MTN-V1-2026';
  const tplV1 = await store.saveTemplateVersion('قالب بيع عقار', baseV1, 'fam-sale-upgrade');
  assert.equal(tplV1.version, 1);

  const editedDoc = C.clone(baseV1);
  editedDoc.sections[0].title = 'الأطراف المتعاقدة (معدل)';
  editedDoc.sections[0].text += '\nملاحظة إضافية للمحرر.';

  const baseV2 = C.clone(baseV1);
  baseV2.fields.push({
    id: 'warrantyPeriod',
    label: 'مدة الضمان',
    kind: 'duration',
    group: 'الضمانات',
    required: false,
    value: '',
  });
  baseV2.sections.push({
    id: 'warranty',
    clauseCode: 'SALE_REAL_ESTATE.WARRANTY',
    title: 'ضمان العيوب الخفية',
    text: 'يضمن البائع خلو العقار من العيوب الخفية مدة {{warrantyPeriod}} شهرًا.',
    align: 'right',
  });
  const tplV2 = await store.saveTemplateVersion('قالب بيع عقار', baseV2, 'fam-sale-upgrade');
  assert.equal(tplV2.version, 2);

  const report = DM.templateCompatibilityReport(
    editedDoc,
    { templateId: tplV1.id, templateFamilyId: 'fam-sale-upgrade', templateVersion: 1 },
    await store.templates(),
  );
  assert.equal(report.hasUpdate, true);
  assert.equal(report.latestVersion, 2);
  assert.equal(report.newClauses.length, 1);
  assert.equal(report.newClauses[0].clauseCode, 'SALE_REAL_ESTATE.WARRANTY');

  const upgraded = DM.upgradeDraftFromTemplate(
    editedDoc,
    { templateId: tplV1.id, templateFamilyId: 'fam-sale-upgrade', templateVersion: 1 },
    report.latestTemplate,
  );
  assert.equal(upgraded.addedSections.length, 1);
  assert.equal(upgraded.addedFields.length, 1);
  assert.equal(upgraded.doc.sections[0].title, 'الأطراف المتعاقدة (معدل)');
  assert.match(upgraded.doc.sections[0].text, /ملاحظة إضافية للمحرر/);
  assert(upgraded.doc.sections.some((s) => s.clauseCode === 'SALE_REAL_ESTATE.WARRANTY'));
  assert.equal(upgraded.meta.templateVersion, 2);
});

test('60 | W3 EXTRACT redacts 9,000,000 price before snap() & restricted roles block DRAFT until VALIDATED', () => {
  const d = C.cleanProject(T.sale());
  const priceField = d.fields.find((f) => f.id === 'price');
  priceField.value = '9000000';
  let rec = C.commit(null, d, 0, 'بداية', 1000, { status: 'DRAFT' });

  // Restricted roles must fail during DRAFT
  assert.equal(DM.canExportRole('DRAFT', 'ENFORCEABLE_COPY', 'final').ok, false);
  assert.equal(DM.canExportRole('DRAFT', 'BOAL', 'draft').ok, false);
  assert.throws(() => DM.prepareRoleView(rec.doc, 'ENFORCEABLE_COPY', rec.meta, { mode: 'final' }), /مسودة/);

  // EXTRACT filters payment & redacts price BEFORE snap()
  const extView = DM.prepareRoleView(rec.doc, 'EXTRACT', rec.meta, { mode: 'draft' });
  assert(!extView.doc.sections.some((s) => s.id === 'payment'));
  const extPin = C.snap(
    { ...rec, doc: extView.doc },
    rec.rev,
    D.layoutVersion,
    { banner: extView.banner, documentRole: 'EXTRACT', masterStyle: extView.masterStyle },
  );
  const plainText = extPin.view.sections.map((s) => s.runs.map((r) => r.text).join('')).join('\n');
  assert(!plainText.includes('9 000 000') && !plainText.includes('9000000'), 'raw or spaced price must be stripped');
  assert(!plainText.includes('تسعة ملايين'), 'money in words must be stripped');
  assert.match(plainText, /حقول محجوبة/);
  assert.match(plainText, /توقيع الموثّق/);
  assert(!plainText.includes('توقيع الطرف الأول'));
  const resumedSnapshot = DM.snapshotRoleView(rec, 'EXTRACT', D.layoutVersion);
  assert.equal(resumedSnapshot.pin.documentRole, 'EXTRACT');
  assert(resumedSnapshot.redactedFields.includes('price'));
  const resumedText = resumedSnapshot.pin.view.sections.map((s) => s.runs.map((r) => r.text).join('')).join('\n');
  assert(!resumedText.includes('9000000'));
  assert(resumedSnapshot.masterStyle);

  // Transition DRAFT -> VALIDATED unblocks ENFORCEABLE_COPY
  rec = C.transitionState(rec, 'VALIDATED', 'notary-1', 'مصادقة للمراجعة');
  assert.equal(rec.meta.status, 'VALIDATED');
  assert.equal(DM.canExportRole(rec.meta.status, 'ENFORCEABLE_COPY', 'final').ok, true);
  const enfView = DM.prepareRoleView(rec.doc, 'ENFORCEABLE_COPY', rec.meta, { mode: 'final' });
  assert.equal(enfView.role.roleId, 'ENFORCEABLE_COPY');

  // Invalid documents cannot be validated; editing a validated draft demotes it;
  // after SIGNED, content changes are rejected while lifecycle transitions remain possible.
  const blank = C.commit(null, T.blank(), 0, 'blank');
  assert.throws(() => C.transitionState(blank, 'VALIDATED'), /غير جاهز/);
  const edited = C.commit(rec, { ...rec.doc, title: 'عقد بعد المراجعة' }, rec.rev);
  assert.equal(edited.meta.status, 'DRAFT');
  const revalidated = C.transitionState(edited, 'VALIDATED');
  const signed = C.transitionState(revalidated, 'SIGNED');
  assert.throws(
    () => C.commit(signed, { ...signed.doc, title: 'تغيير بعد التوقيع' }, signed.rev),
    /مجمّد/,
  );
  assert.throws(
    () => C.commit(signed, signed.doc, signed.rev, 'تجاوز دورة الحالة', Date.now(), { ...signed.meta, status: 'DRAFT' }),
    /انتقال حالة غير مسموح/,
  );
  const registered = C.transitionState(signed, 'REGISTERED');
  assert.equal(registered.meta.status, 'REGISTERED');
  const published = C.transitionState(registered, 'PUBLISHED');
  const archived = C.transitionState(published, 'ARCHIVED');
  for (const frozen of [registered, published, archived]) {
    assert.throws(
      () => C.commit(frozen, { ...frozen.doc, title: 'تغيير بعد التجميد' }, frozen.rev),
      /مجمّد/,
    );
  }
});

test('61 | W4 + W5 chained SHA-256 history, partyRoles sync to doc, tamper detection, & backup round-trip', async () => {
  const store = await globalThis.MatnStore.create();
  const sess = Session.create(store, { delay: 10 });
  const r1 = await sess.start(T.sale(), 'إنشاء');
  const p = P.createParty({ kind: 'individual', name: 'علي سالم', nationalId: '998877' });
  const r2 = await sess.updateMeta(
    (m) => ({ ...m, partyRoles: { seller: P.bindRole(p, 'seller', 'بائع') } }),
    'ربط طرف',
  );
  const r3 = await sess.transitionState('VALIDATED', 'author-1', 'جاهز');
  assert.equal(r3.rev, 3);
  assert.equal(r3.doc.partyRoles.seller.snapshot.name, 'علي سالم');
  assert.equal(r2.prevHash, r1.sha256);
  assert.equal(r3.prevHash, r2.sha256);

  const checkOk = C.verifyChain(r3.history);
  assert.equal(checkOk.ok, true);
  assert.equal(checkOk.checked, 3);

  // Tampering historical doc must invalidate chain
  const tampered = C.clone(r3.history);
  tampered[1].doc.title = 'عنوان مزوّر';
  const checkBad = C.verifyChain(tampered);
  assert.equal(checkBad.ok, false);
  assert.equal(checkBad.brokenAtRev, 2);

  // Backup sanitize & verify preserves prevHash and sha256 chain across clean store restore
  const archive = await BK.buildWorkspaceBackup({
    drafts: await store.all(),
    templates: await store.templates(),
    parties: await store.parties(),
    artifacts: await store.artifacts(),
  });
  const verified = await BK.verifyWorkspaceBackup(JSON.stringify(archive));
  const store2 = await globalThis.MatnStore.create();
  await store2.restoreBackup(verified.payload, 'replace');
  const restoredDraft = (await store2.all())[0];
  assert.equal(C.verifyChain(restoredDraft.history).ok, true);
  assert.equal(restoredDraft.meta.status, 'VALIDATED');
});

test('62 | W6 signed portable template (matn.template/1) verifies SHA-256 and rejects tampering/duplicates', async () => {
  const store1 = await globalThis.MatnStore.create();
  const draft = DM.buildDraftFromType('commercial_lease', 'ORIGINAL');
  const tpl = await store1.saveTemplateVersion('قالب إيجار تجاري', draft, 'fam-comm-lease');
  const pkg = DM.exportPortableTemplate({ ...tpl, name: tpl.title });
  assert.equal(pkg.format, 'matn.template/1');
  assert.match(pkg.sha256, /^[0-9a-f]{64}$/);

  const store2 = await globalThis.MatnStore.create();
  const imported = DM.importPortableTemplate(JSON.stringify(pkg), await store2.templates());
  const saved = await store2.importTemplate(imported);
  assert.equal(saved.frozenSha256, pkg.sha256);

  // Tamper must fail
  const tampered = { ...pkg, name: 'قالب معدل خلسة' };
  assert.throws(() => DM.importPortableTemplate(tampered, []), /سلامة حزمة القالب/);

  const existingList = await store2.templates();
  // Duplicate ID must fail
  assert.throws(() => DM.importPortableTemplate(pkg, existingList), /مكرر/);

  // Duplicate (familyId, version) with different ID must fail
  const dupVer = DM.exportPortableTemplate({ ...tpl, id: 'different-id-999', name: tpl.title });
  assert.throws(() => DM.importPortableTemplate(dupVer, existingList), /نفس العائلة والإصدار/);
});

test('63 | docStyle inheritance: reference DOCX exports header & Amiri font and passes docStyle on import', async () => {
  const d = C.cleanProject(T.sale());
  const masterStyle = {
    fontFamily: 'Amiri',
    mar: { top: 1020, right: 1200, bottom: 1134, left: 1200 },
    headerText: 'ترويسة مكتب التوثيق المرجعية',
    footerText: 'تذييل مرجعي موحد',
  };
  const pin = C.snap(C.commit(null, d, 0), 1, D.layoutVersion, { masterStyle });
  const bytes = D.make(pin, { masterStyle });
  const files = await DI.readZip(bytes);
  assert(files.has('word/header1.xml'), 'expected word/header1.xml when headerText is configured');
  const hdrXml = new TextDecoder().decode(files.get('word/header1.xml'));
  assert.match(hdrXml, /ترويسة مكتب التوثيق المرجعية/);
  const stylesXml = new TextDecoder().decode(files.get('word/styles.xml'));
  assert.match(stylesXml, /w:ascii="Amiri"/);

  const parsed = await DI.parseDocx(bytes);
  assert.equal(parsed.docStyle.fontFamily, 'Amiri');
  assert.equal(parsed.docStyle.headerText, 'ترويسة مكتب التوثيق المرجعية');
  assert.deepEqual(parsed.docStyle.mar, masterStyle.mar);

  const diff = DI.diffAgainstDoc(d, parsed);
  const applied = DI.applyImportDiff(d, diff, {
    docStyle: parsed.docStyle,
    applyDocStyle: true,
  });
  assert.equal(applied.docStyle.fontFamily, 'Amiri');
  assert.equal(applied.docStyle.headerText, 'ترويسة مكتب التوثيق المرجعية');
});

test('64 | N7 BiDi isolation splits Latin codes out of RTL runs while preserving Arabic numbers in RTL', async () => {
  const d = C.cleanProject(T.sale());
  d.ref = 'MTN-2026-BIDI';
  d.fields.find((f) => f.id === 'price').value = '1234567';
  d.sections[0].text = 'حضر البائع {{seller}} بموجب عقد رقم WQ-1 والمبلغ {{price}} دج.';
  const pin = C.snap(C.commit(null, d, 0), 1, D.layoutVersion);
  const files = await DI.readZip(D.make(pin));
  const docXml = new TextDecoder().decode(files.get('word/document.xml'));

  // Extract all <w:r>...</w:r> elements
  const runs = [...docXml.matchAll(/<w:r>([\s\S]*?)<\/w:r>/g)].map((m) => m[1]);
  const wqRun = runs.find((r) => r.includes('WQ-1'));
  const arRun = runs.find((r) => r.includes('بموجب عقد رقم'));
  assert(wqRun, 'expected dedicated run containing WQ-1');
  assert(!wqRun.includes('<w:rtl/>'), 'Latin run WQ-1 must NOT have <w:rtl/>');
  assert(arRun && arRun.includes('<w:rtl/>'), 'Arabic run must retain <w:rtl/>');
  assert(runs.some((r) => r.includes('1\u202f234\u202f567,00 دج') && r.includes('<w:rtl/>')));
});

test('65 | M26 StorageAdapter decouples session/export/meta logic across local and transport backends', async () => {
  const rawStore = await globalThis.MatnStore.create();
  const localAdapter = SA.createLocalAdapter(rawStore);
  assert.equal(localAdapter.mode, 'standalone');
  assert.equal(localAdapter.capabilities.offline, true);
  assert.equal(localAdapter.capabilities.lanSync, false);
  SA.assertAdapterContract(localAdapter);

  // Full export lifecycle through localAdapter via MatnSession
  const sessLocal = Session.create(localAdapter, { delay: 10 });
  const rec0 = await sessLocal.start(T.sale(), 'إنشاء عبر المهايئ المحلي');
  assert.equal(rec0.rev, 1);
  const extPrep = DM.prepareRoleView(rec0.doc, 'EXTRACT', rec0.meta, { mode: 'draft' });
  const pin = C.snap(
    { ...rec0, doc: extPrep.doc },
    rec0.rev,
    D.layoutVersion,
    { banner: extPrep.banner, documentRole: 'EXTRACT', masterStyle: extPrep.masterStyle },
  );
  const job = await sessLocal.beginExport(pin, 'docx', 'extract');
  assert(job && job.id);
  const bytes = D.make(pin, { copyRole: 'extract', masterStyle: extPrep.masterStyle });
  const recSaved = await sessLocal.receipt(pin, 'docx', 'a'.repeat(64), 'extract', job.id);
  assert.equal(recSaved.rev, 1);
  assert.equal((await localAdapter.pendingExportJobs()).length, 0);
  assert.equal((await localAdapter.artifacts()).length, 1);

  // Transport-backed adapter simulating LAN/IPC bridge backed by separate store
  const backing = await globalThis.MatnStore.create();
  const ops = [];
  const transport = SA.createTransportAdapter(async (op, params) => {
    ops.push(op);
    switch (op) {
      case 'drafts.all':
        return backing.all();
      case 'drafts.load':
        return backing.load(params.key);
      case 'drafts.save':
        return backing.save(params.key, params.doc, params.expected, params.note, params.extraMeta);
      case 'drafts.saveMeta':
        return backing.saveMeta(params.key, () => params.meta, params.note);
      case 'drafts.transitionState':
        return backing.transitionState(params.key, params.targetState, params.actor, params.note);
      case 'drafts.approve':
        return backing.approve(params.key, params.rev, params.reviewer, params.note);
      case 'exports.record':
        return backing.record(params.key, params.rev, params.type, params.layoutVersion, params.sha256, params.copyRole, params.documentRole);
      case 'exports.recordArtifact':
        return backing.recordArtifact(params.key, params.rev, params.type, params.layoutVersion, params.sha256, params.copyRole, params.documentRole);
      case 'exports.enqueue':
        return backing.enqueueExportJob(params.key, params.rev, params.type, params.layoutVersion, params.copyRole, params.details);
      case 'exports.complete':
        return backing.completeExportJob(params.jobId, params.sha256);
      case 'exports.fail':
        return backing.failExportJob(params.jobId, params.errMsg);
      case 'exports.dismiss':
        return backing.dismissExportJob(params.jobId);
      case 'exports.pending':
        return backing.pendingExportJobs();
      case 'exports.allJobs':
        return backing.allExportJobs();
      case 'templates.all':
        return backing.templates();
      case 'templates.saveVersion':
        return backing.saveTemplateVersion(params.title, params.doc, params.familyId, params.extra);
      case 'templates.import':
        return backing.importTemplate(params.tplObj);
      case 'templates.delete':
        return backing.deleteTemplate(params.id);
      case 'parties.all':
        return backing.parties();
      case 'parties.save':
        return backing.saveParty(params.party);
      case 'parties.delete':
        return backing.deleteParty(params.id);
      case 'artifacts.all':
        return backing.artifacts();
      case 'backup.restore':
        return backing.restoreBackup(params.payload, params.mode);
      default:
        throw new Error(`Unknown transport op: ${op}`);
    }
  }, { kind: 'lan-ipc-test', mode: 'lan-optional' });

  assert.equal(transport.capabilities.lanSync, true);
  const sessRemote = Session.create(transport, { delay: 10 });
  const r1 = await sessRemote.start(T.sale(), 'إنشاء عبر النقل');
  assert.equal(r1.rev, 1);
  const r2 = await sessRemote.updateMeta((m) => ({ ...m, tags: ['اختبار-نقل'] }), 'تحديث وصفي');
  assert.deepEqual(r2.meta.tags, ['اختبار-نقل']);
  const r3 = await sessRemote.transitionState('VALIDATED', 'writer-1', 'اعتماد مرحلة');
  assert.equal(r3.meta.status, 'VALIDATED');
  await assert.rejects(
    () => sessRemote.updateMeta((m) => ({ ...m, status: 'SIGNED' }), 'محاولة تجاوز انتقال الحالة'),
    /انتقال الحالة المصرّح به/,
  );
  const recoveryPin = C.snap(r3, r3.rev, D.layoutVersion);
  const recoveredJob = await sessRemote.beginExport(recoveryPin, 'docx', 'standard', { documentRole: 'REFERENCE_COPY' });
  assert.equal(recoveredJob.documentRole, 'REFERENCE_COPY');
  assert(ops.includes('drafts.save'));
  assert(ops.includes('drafts.saveMeta'));
  assert(ops.includes('drafts.transitionState'));
  assert(bytes.length > 500);
});
test('backup sanitation scrubs legacy template values and party identity snapshots', async () => {
  const doc = C.cleanProject(T.sale());
  doc.partyRoles = { seller: { snapshot: { name: 'هوية لا يجب نسخها' } } };
  const backup = await BK.buildWorkspaceBackup({
    templates: [{
      id: 'legacy-template',
      familyId: 'legacy-family',
      version: 1,
      title: 'قالب قديم',
      frozenSha256: 'a'.repeat(64),
      doc,
    }],
  });
  const cleanTemplate = backup.records.templates[0];
  assert(cleanTemplate.doc.fields.every((field) => field.value === ''));
  assert.equal(cleanTemplate.doc.partyRoles, undefined);
  assert.equal(cleanTemplate.frozenSha256, undefined, 'discard hash when sanitation changes its content');
  const verified = await BK.verifyWorkspaceBackup(backup);
  assert.equal(verified.payload.records.templates[0].doc.partyRoles, undefined);
});

test('DOCX import rejects oversized entries and enforces the inflate cap even if ZIP sizes lie', async () => {
  const oversized = 'x'.repeat(5 * 1024 * 1024 + 1);
  const zip = makeTestZip({ 'word/document.xml': oversized }, { deflate: true });
  await assert.rejects(() => DI.parseDocx(zip), /يتجاوز أحد محتويات DOCX الحد المسموح/);

  // A hostile archive can under-report its uncompressed size; the decompressor still must cap output.
  const lyingZip = makeTestZip({ 'word/document.xml': oversized }, { deflate: true });
  const view = new DataView(lyingZip.buffer, lyingZip.byteOffset, lyingZip.byteLength);
  let centralOffset = -1;
  for (let i = 0; i <= lyingZip.length - 4; i++) {
    if (lyingZip[i] === 0x50 && lyingZip[i + 1] === 0x4b && lyingZip[i + 2] === 0x01 && lyingZip[i + 3] === 0x02) {
      centralOffset = i;
      break;
    }
  }
  assert.notEqual(centralOffset, -1);
  view.setUint32(22, 0, true);
  view.setUint32(centralOffset + 24, 0, true);
  await assert.rejects(() => DI.parseDocx(lyingZip), /يتجاوز محتوى DOCX الحد المسموح بعد فك الضغط/);
});
