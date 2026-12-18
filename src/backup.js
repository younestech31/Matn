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
      ? rawDraft.history.map((h) => {
          const item = {
            rev: Number(h.rev),
            why: C.label(h.why || 'تعديل'),
            time: Number(h.time) || 0,
            doc: C.cleanProject(h.doc),
          };
          if (h.meta && typeof h.meta === 'object') item.meta = C.clone(h.meta);
          if (typeof h.prevHash === 'string' && h.prevHash) item.prevHash = h.prevHash;
          if (typeof h.sha256 === 'string' && h.sha256) item.sha256 = h.sha256;
          return item;
        })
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
          if (typeof e.documentRole === 'string' && /^[A-Z][A-Z0-9_]{0,79}$/.test(e.documentRole)) {
            item.documentRole = e.documentRole;
          }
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
    const draftOut = {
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
    if (typeof rawDraft.prevHash === 'string' && rawDraft.prevHash) draftOut.prevHash = rawDraft.prevHash;
    if (typeof rawDraft.sha256 === 'string' && rawDraft.sha256) draftOut.sha256 = rawDraft.sha256;
    return draftOut;
  }

  function sanitizeTemplate(rawTpl) {
    if (!rawTpl || typeof rawTpl !== 'object' || typeof rawTpl.id !== 'string' || !rawTpl.id) {
      throw new Error('قالب غير صالح داخل النسخة الاحتياطية.');
    }
    const familyId = String(rawTpl.familyId || rawTpl.id);
    const version = Math.max(1, Number(rawTpl.version) || 1);
    const title = C.label(rawTpl.title || 'قالب محلي');
    const originalDoc = C.cleanProject(rawTpl.doc);
    const cleanDoc = C.freshTemplate(originalDoc);
    const tplOut = {
      id: rawTpl.id,
      familyId,
      version,
      time: Number(rawTpl.time) || 0,
      title,
      schemaVersion: 1,
      doc: cleanDoc,
    };
    if (rawTpl.contractTypeId) tplOut.contractTypeId = String(rawTpl.contractTypeId);
    if (rawTpl.role) tplOut.role = String(rawTpl.role);
    if (rawTpl.masterStyle && typeof rawTpl.masterStyle === 'object') tplOut.masterStyle = C.clone(rawTpl.masterStyle);
    if (rawTpl.frozenSha256 && C.canonical(originalDoc) === C.canonical(cleanDoc)) {
      tplOut.frozenSha256 = String(rawTpl.frozenSha256);
    }
    return tplOut;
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
    if (typeof rawArt.documentRole === 'string' && /^[A-Z][A-Z0-9_]{0,79}$/.test(rawArt.documentRole)) {
      art.documentRole = rawArt.documentRole;
    }
    return art;
  }

  function sanitizeExportJob(rawJob) {
    if (!rawJob || typeof rawJob !== 'object' || typeof rawJob.id !== 'string' || !rawJob.id) {
      throw new Error('سجل مهمة إخراج غير صالح داخل النسخة الاحتياطية.');
    }
    const status = ['pending', 'failed', 'completed'].includes(rawJob.status) ? rawJob.status : 'pending';
    const copyRole = ['standard', 'original', 'extract'].includes(rawJob.copyRole) ? rawJob.copyRole : 'standard';
    const job = {
      id: rawJob.id,
      key: String(rawJob.key || ''),
      rev: Number(rawJob.rev) || 0,
      type: rawJob.type === 'docx' ? 'docx' : 'print',
      layoutVersion: C.label(rawJob.layoutVersion || 'matn-a4-v1'),
      copyRole,
      status,
      startedAt: Number(rawJob.startedAt) || 0,
      sha256: String(rawJob.sha256 || ''),
      error: C.label(rawJob.error || ''),
    };
    if (typeof rawJob.documentRole === 'string' && /^[A-Z][A-Z0-9_]{0,79}$/.test(rawJob.documentRole)) {
      job.documentRole = rawJob.documentRole;
    }
    if (rawJob.sourceDoc && typeof rawJob.sourceDoc === 'object') {
      job.sourceDoc = C.cleanProject(rawJob.sourceDoc);
    }
    if (rawJob.sourceMeta && typeof rawJob.sourceMeta === 'object' && !Array.isArray(rawJob.sourceMeta)) {
      job.sourceMeta = C.clone(rawJob.sourceMeta);
    }
    if (Number.isFinite(Number(rawJob.sourceTime))) job.sourceTime = Number(rawJob.sourceTime);
    if (rawJob.failedAt) job.failedAt = Number(rawJob.failedAt) || 0;
    if (rawJob.completedAt) job.completedAt = Number(rawJob.completedAt) || 0;
    return job;
  }

  function summarizeRecords(records) {
    const drafts = records.drafts || [];
    const exportJobs = records.exportJobs || [];
    return {
      drafts: drafts.length,
      revisions: drafts.reduce((sum, d) => sum + (d.history?.length || 0), 0),
      events: drafts.reduce((sum, d) => sum + (d.events?.length || 0), 0),
      approvals: drafts.reduce((sum, d) => sum + (d.approvals?.length || 0), 0),
      templates: (records.templates || []).length,
      parties: (records.parties || []).length,
      artifacts: (records.artifacts || []).length,
      exportJobs: exportJobs.length,
      pendingJobs: exportJobs.filter((j) => j.status !== 'completed').length,
    };
  }

  async function buildWorkspaceBackup({
    drafts = [],
    templates = [],
    parties = [],
    artifacts = [],
    exportJobs = [],
    exportedAt = Date.now(),
  } = {}) {
    const records = {
      drafts: drafts.map(sanitizeDraft).sort((a, b) => a.id.localeCompare(b.id)),
      templates: templates.map(sanitizeTemplate).sort((a, b) => a.id.localeCompare(b.id)),
      parties: parties.map(sanitizeParty).sort((a, b) => a.id.localeCompare(b.id)),
      artifacts: artifacts.map(sanitizeArtifact).sort((a, b) => a.id.localeCompare(b.id)),
      exportJobs: exportJobs.map(sanitizeExportJob).sort((a, b) => a.id.localeCompare(b.id)),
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
      exportJobsSha256: await sha256Hex(records.exportJobs),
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
    const hasExportJobs = Object.hasOwn(parsed.records, 'exportJobs');
    const records = {
      drafts: (parsed.records.drafts || []).map(sanitizeDraft).sort((a, b) => a.id.localeCompare(b.id)),
      templates: (parsed.records.templates || []).map(sanitizeTemplate).sort((a, b) => a.id.localeCompare(b.id)),
      parties: (parsed.records.parties || []).map(sanitizeParty).sort((a, b) => a.id.localeCompare(b.id)),
      artifacts: (parsed.records.artifacts || []).map(sanitizeArtifact).sort((a, b) => a.id.localeCompare(b.id)),
    };
    if (hasExportJobs) {
      records.exportJobs = (parsed.records.exportJobs || []).map(sanitizeExportJob).sort((a, b) => a.id.localeCompare(b.id));
    }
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
    if (hasExportJobs && parsed.manifest.exportJobsSha256 && (await sha256Hex(records.exportJobs)) !== parsed.manifest.exportJobsSha256) {
      throw new Error('بصمة طابور مهام الإخراج في النسخة الاحتياطية غير متطابقة.');
    }
    const expectedDrafts = new Map((parsed.manifest.draftChecksums || []).map((c) => [c.id, c]));
    for (const d of records.drafts) {
      const exp = expectedDrafts.get(d.id);
      if (exp && (await sha256Hex(d)) !== exp.sha256) {
        throw new Error(`بصمة المسودة «${d.doc.title}» غير متطابقة.`);
      }
    }
    const normalizedRecords = hasExportJobs ? records : { ...records, exportJobs: [] };
    const counts = summarizeRecords(normalizedRecords);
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
        records: normalizedRecords,
        manifest: parsed.manifest,
      },
    };
  }

  function getWebCrypto() {
    if (globalThis.crypto?.subtle && globalThis.crypto?.getRandomValues) return globalThis.crypto;
    if (typeof require === 'function') {
      const nc = require('node:crypto');
      if (nc.webcrypto?.subtle) return nc.webcrypto;
    }
    throw new Error('لا يتوفر WebCrypto AES-GCM لتشفير النسخة الاحتياطية في هذه البيئة.');
  }

  function bytesToBase64(bytes) {
    if (typeof Buffer !== 'undefined') return Buffer.from(bytes).toString('base64');
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }

  function base64ToBytes(b64) {
    if (typeof Buffer !== 'undefined') return new Uint8Array(Buffer.from(b64, 'base64'));
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  async function deriveAesKey(passphrase, salt, iterations) {
    const wc = getWebCrypto();
    const baseKey = await wc.subtle.importKey('raw', enc.encode(passphrase), 'PBKDF2', false, ['deriveKey']);
    return wc.subtle.deriveKey(
      { name: 'PBKDF2', salt, iterations, hash: 'SHA-256' },
      baseKey,
      { name: 'AES-GCM', length: 256 },
      false,
      ['encrypt', 'decrypt'],
    );
  }

  function isEncryptedBackup(rawPayload) {
    try {
      const parsed = typeof rawPayload === 'string' ? JSON.parse(rawPayload) : rawPayload;
      return parsed?.format === 'matn-desktop-backup-encrypted' && parsed?.version === 1;
    } catch {
      return false;
    }
  }

  async function encryptWorkspaceBackup(backupObj, passphrase) {
    const secret = String(passphrase || '');
    if (secret.length < 8) {
      throw new Error('يلزم عبارة مرور من 8 محارف على الأقل لتشفير النسخة الاحتياطية.');
    }
    const wc = getWebCrypto();
    const iterations = 250000;
    const salt = wc.getRandomValues(new Uint8Array(16));
    const iv = wc.getRandomValues(new Uint8Array(12));
    const key = await deriveAesKey(secret, salt, iterations);
    const plaintext = enc.encode(JSON.stringify(backupObj));
    const cipherBuf = await wc.subtle.encrypt({ name: 'AES-GCM', iv }, key, plaintext);
    return {
      format: 'matn-desktop-backup-encrypted',
      version: 1,
      kdf: 'PBKDF2-SHA256',
      iterations,
      cipher: 'AES-256-GCM',
      exportedAt: backupObj.exportedAt || Date.now(),
      salt: bytesToBase64(salt),
      iv: bytesToBase64(iv),
      ciphertext: bytesToBase64(new Uint8Array(cipherBuf)),
    };
  }

  async function decryptWorkspaceBackup(rawPayload, passphrase) {
    const parsed = typeof rawPayload === 'string' ? JSON.parse(rawPayload) : rawPayload;
    if (!parsed || parsed.format !== 'matn-desktop-backup-encrypted' || parsed.version !== 1) {
      throw new Error('صيغة النسخة الاحتياطية المشفّرة غير صالحة.');
    }
    const secret = String(passphrase || '');
    if (!secret) throw new Error('أدخل عبارة مرور فك التشفير أولًا.');
    const wc = getWebCrypto();
    const iterations = Math.max(100000, Number(parsed.iterations) || 250000);
    const salt = base64ToBytes(parsed.salt);
    const iv = base64ToBytes(parsed.iv);
    const cipherBytes = base64ToBytes(parsed.ciphertext);
    const key = await deriveAesKey(secret, salt, iterations);
    let plainBuf;
    try {
      plainBuf = await wc.subtle.decrypt({ name: 'AES-GCM', iv }, key, cipherBytes);
    } catch {
      throw new Error('تعذر فك تشفير النسخة الاحتياطية: عبارة المرور غير صحيحة أو الملف تعرّض للتعديل.');
    }
    const decoded = new TextDecoder().decode(plainBuf);
    return verifyWorkspaceBackup(decoded);
  }

  return {
    sha256Hex,
    summarizeRecords,
    buildWorkspaceBackup,
    verifyWorkspaceBackup,
    isEncryptedBackup,
    encryptWorkspaceBackup,
    decryptWorkspaceBackup,
  };
});
