/* Matn — standalone offline desktop backup & checksum verification.
   Zero dependencies; uses SubtleCrypto in browser or node:crypto in Node. */
(function (root, factory) {
  const deps =
    typeof module === 'object' && module.exports ? require('./core.js') : root.MatnCore;
  const api = factory(deps);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnBackup = api;
})(globalThis, function (C) {
  'use strict';

  const enc = new TextEncoder();

  function stableStringify(value) {
    if (value === null || typeof value !== 'object') return JSON.stringify(value);
    if (Array.isArray(value)) return '[' + value.map(stableStringify).join(',') + ']';
    const keys = Object.keys(value).sort();
    return (
      '{' +
      keys
        .filter((k) => value[k] !== undefined)
        .map((k) => JSON.stringify(k) + ':' + stableStringify(value[k]))
        .join(',') +
      '}'
    );
  }

  async function sha256Hex(value) {
    const bytes = value instanceof Uint8Array ? value : enc.encode(typeof value === 'string' ? value : stableStringify(value));
    if (globalThis.crypto?.subtle) {
      const digest = await globalThis.crypto.subtle.digest('SHA-256', bytes);
      return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
    }
    if (typeof require === 'function') {
      return require('node:crypto').createHash('sha256').update(bytes).digest('hex');
    }
    throw new Error('لا تتوفر دالة SHA-256 للتحقق من النسخة الاحتياطية');
  }

  function sanitizeDraft(rawDraft) {
    if (!rawDraft || typeof rawDraft !== 'object' || typeof rawDraft.id !== 'string' || !rawDraft.id) {
      throw new Error('سجل مسودة غير صالح داخل النسخة الاحتياطية.');
    }
    const cleanDoc = C.cleanProject(rawDraft.doc);
    const history = Array.isArray(rawDraft.history)
      ? rawDraft.history.map((h) => ({
          rev: Number(h.rev),
          why: C.label(h.why || 'تعديل'),
          time: Number(h.time) || 0,
          doc: C.cleanProject(h.doc),
        }))
      : [];
    const events = Array.isArray(rawDraft.events)
      ? rawDraft.events.map((e) => {
          const item = {
            rev: Number(e.rev),
            type: e.type === 'docx' ? 'docx' : 'print',
            layoutVersion: C.label(e.layoutVersion || 'matn-a4-v1'),
            sha256: String(e.sha256 || ''),
            time: Number(e.time) || 0,
          };
          if (['standard', 'original', 'extract'].includes(e.copyRole)) item.copyRole = e.copyRole;
          return item;
        })
      : [];
    const approvals = Array.isArray(rawDraft.approvals)
      ? rawDraft.approvals.map((a) => ({
          rev: Number(a.rev),
          reviewer: C.label(a.reviewer || 'مراجع محلي'),
          note: C.label(a.note || ''),
          at: Number(a.at) || 0,
          notice: C.label(a.notice || 'اعتماد مراجعة داخلي محلي — لا يمثل توقيعًا رسميًا'),
        }))
      : [];
    return {
      id: rawDraft.id,
      rev: Number(rawDraft.rev) || 1,
      why: C.label(rawDraft.why || ''),
      time: Number(rawDraft.time) || 0,
      doc: cleanDoc,
      history,
      events,
      approvals,
      meta: rawDraft.meta && typeof rawDraft.meta === 'object' ? C.clone(rawDraft.meta) : {},
    };
  }

  function sanitizeTemplate(rawTpl) {
    if (!rawTpl || typeof rawTpl !== 'object' || typeof rawTpl.id !== 'string' || !rawTpl.id) {
      throw new Error('قالب غير صالح داخل النسخة الاحتياطية.');
    }
    return {
      id: rawTpl.id,
      familyId: String(rawTpl.familyId || rawTpl.id),
      version: Math.max(1, Number(rawTpl.version) || 1),
      time: Number(rawTpl.time) || 0,
      title: C.label(rawTpl.title || 'قالب محلي'),
      schemaVersion: 1,
      doc: C.cleanProject(rawTpl.doc),
    };
  }

  function sanitizeParty(rawParty) {
    if (!rawParty || typeof rawParty !== 'object' || typeof rawParty.id !== 'string' || !rawParty.id) {
      throw new Error('سجل طرف غير صالح داخل النسخة الاحتياطية.');
    }
    const kind = ['individual', 'group', 'entity'].includes(rawParty.kind) ? rawParty.kind : 'individual';
    const name = C.label(rawParty.name || '');
    if (!name) throw new Error('طرف بلا اسم داخل النسخة الاحتياطية.');
    return {
      id: rawParty.id,
      version: Math.max(1, Number(rawParty.version) || 1),
      kind,
      name,
      identifier: C.label(rawParty.identifier || ''),
      capacity: C.label(rawParty.capacity || ''),
      address: C.label(rawParty.address || ''),
      members: Array.isArray(rawParty.members) ? C.clone(rawParty.members) : [],
      representative: rawParty.representative ? C.clone(rawParty.representative) : null,
      updatedAt: Number(rawParty.updatedAt) || 0,
    };
  }

  function sanitizeArtifact(rawArt) {
    if (!rawArt || typeof rawArt !== 'object' || typeof rawArt.id !== 'string' || !rawArt.id) {
      throw new Error('أثر إخراج غير صالح داخل النسخة الاحتياطية.');
    }
    const art = {
      id: rawArt.id,
      key: String(rawArt.key || ''),
      rev: Number(rawArt.rev) || 0,
      type: rawArt.type === 'docx' ? 'docx' : 'print',
      layoutVersion: C.label(rawArt.layoutVersion || 'matn-a4-v1'),
      sha256: String(rawArt.sha256 || ''),
      at: Number(rawArt.at) || 0,
    };
    if (['standard', 'original', 'extract'].includes(rawArt.copyRole)) art.copyRole = rawArt.copyRole;
    return art;
  }

  function summarizeRecords(records) {
    const drafts = records.drafts || [];
    return {
      drafts: drafts.length,
      revisions: drafts.reduce((sum, d) => sum + (d.history?.length || 0), 0),
      events: drafts.reduce((sum, d) => sum + (d.events?.length || 0), 0),
      approvals: drafts.reduce((sum, d) => sum + (d.approvals?.length || 0), 0),
      templates: (records.templates || []).length,
      parties: (records.parties || []).length,
      artifacts: (records.artifacts || []).length,
    };
  }

  async function buildWorkspaceBackup({
    drafts = [],
    templates = [],
    parties = [],
    artifacts = [],
    exportedAt = Date.now(),
  } = {}) {
    const records = {
      drafts: drafts.map(sanitizeDraft).sort((a, b) => a.id.localeCompare(b.id)),
      templates: templates.map(sanitizeTemplate).sort((a, b) => a.id.localeCompare(b.id)),
      parties: parties.map(sanitizeParty).sort((a, b) => a.id.localeCompare(b.id)),
      artifacts: artifacts.map(sanitizeArtifact).sort((a, b) => a.id.localeCompare(b.id)),
    };
    const draftChecksums = [];
    for (const d of records.drafts) {
      draftChecksums.push({
        id: d.id,
        rev: d.rev,
        title: d.doc.title,
        revisions: d.history.length,
        events: d.events.length,
        approvals: d.approvals.length,
        sha256: await sha256Hex(d),
      });
    }
    const counts = summarizeRecords(records);
    const manifest = {
      bundleSha256: await sha256Hex(records),
      templatesSha256: await sha256Hex(records.templates),
      partiesSha256: await sha256Hex(records.parties),
      artifactsSha256: await sha256Hex(records.artifacts),
      draftChecksums,
    };
    return {
      format: 'matn-desktop-backup',
      version: 1,
      exportedAt,
      counts,
      records,
      manifest,
    };
  }

  async function verifyWorkspaceBackup(rawPayload) {
    const parsed = typeof rawPayload === 'string' ? JSON.parse(rawPayload) : rawPayload;
    if (!parsed || parsed.format !== 'matn-desktop-backup' || parsed.version !== 1) {
      throw new Error('يلزم ملف نسخة احتياطية مكتبية بصيغة matn-desktop-backup بالإصدار 1.');
    }
    if (!parsed.records || !parsed.manifest || typeof parsed.manifest.bundleSha256 !== 'string') {
      throw new Error('النسخة الاحتياطية تفتقر إلى سجل البصمات (manifest).');
    }
    const records = {
      drafts: (parsed.records.drafts || []).map(sanitizeDraft).sort((a, b) => a.id.localeCompare(b.id)),
      templates: (parsed.records.templates || []).map(sanitizeTemplate).sort((a, b) => a.id.localeCompare(b.id)),
      parties: (parsed.records.parties || []).map(sanitizeParty).sort((a, b) => a.id.localeCompare(b.id)),
      artifacts: (parsed.records.artifacts || []).map(sanitizeArtifact).sort((a, b) => a.id.localeCompare(b.id)),
    };
    const actualBundleHash = await sha256Hex(records);
    if (actualBundleHash !== parsed.manifest.bundleSha256) {
      throw new Error('فشل التحقق من سلامة النسخة الاحتياطية: بصمة SHA-256 الإجمالية غير متطابقة.');
    }
    if (parsed.manifest.templatesSha256 && (await sha256Hex(records.templates)) !== parsed.manifest.templatesSha256) {
      throw new Error('بصمة القوالب في النسخة الاحتياطية غير متطابقة.');
    }
    if (parsed.manifest.partiesSha256 && (await sha256Hex(records.parties)) !== parsed.manifest.partiesSha256) {
      throw new Error('بصمة سجل الأطراف في النسخة الاحتياطية غير متطابقة.');
    }
    if (parsed.manifest.artifactsSha256 && (await sha256Hex(records.artifacts)) !== parsed.manifest.artifactsSha256) {
      throw new Error('بصمة آثار الإخراج في النسخة الاحتياطية غير متطابقة.');
    }
    const expectedDrafts = new Map((parsed.manifest.draftChecksums || []).map((c) => [c.id, c]));
    for (const d of records.drafts) {
      const exp = expectedDrafts.get(d.id);
      if (exp && (await sha256Hex(d)) !== exp.sha256) {
        throw new Error(`بصمة المسودة «${d.doc.title}» غير متطابقة.`);
      }
    }
    const counts = summarizeRecords(records);
    return {
      ok: true,
      summary: {
        ...counts,
        exportedAt: Number(parsed.exportedAt) || 0,
        bundleSha256: actualBundleHash,
        draftsDetail: parsed.manifest.draftChecksums || [],
      },
      payload: {
        format: 'matn-desktop-backup',
        version: 1,
        exportedAt: Number(parsed.exportedAt) || 0,
        counts,
        records,
        manifest: parsed.manifest,
      },
    };
  }

  return {
    sha256Hex,
    summarizeRecords,
    buildWorkspaceBackup,
    verifyWorkspaceBackup,
  };
});
