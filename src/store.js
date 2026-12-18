/* A local transaction is shared by drafts and export receipts. The no-storage viewer uses RAM only. */
(function (global) {
  'use strict';
  const C = global.MatnCore;
  function open() {
    return new Promise((resolve) => {
      let done = false;
      const timer = setTimeout(() => finish(null), 2400);
      function finish(v) {
        if (!done) {
          done = true;
          clearTimeout(timer);
          resolve(v);
        } else v?.close();
      }
      try {
        const q = indexedDB.open('Matn_Studio_v1', 3);
        q.onupgradeneeded = () => {
          for (const s of ['drafts', 'templates', 'parties', 'artifacts', 'exportJobs']) {
            if (!q.result.objectStoreNames.contains(s)) q.result.createObjectStore(s, { keyPath: 'id' });
          }
        };
        q.onblocked = q.onerror = () => finish(null);
        q.onsuccess = () => finish(q.result);
      } catch {
        finish(null);
      }
    });
  }
  function artifactKey(key, rev, type, layoutVersion, copyRole = 'standard', documentRole = '') {
    const role = ['original', 'extract'].includes(copyRole) ? copyRole : 'standard';
    const defaultDocumentRole = role === 'extract' ? 'EXTRACT' : role === 'original' ? 'ORIGINAL' : '';
    const base = role === 'standard'
      ? `${key}:${rev}:${type}:${layoutVersion}`
      : `${key}:${rev}:${type}:${layoutVersion}:${role}`;
    return documentRole && documentRole !== defaultDocumentRole ? `${base}:role-${documentRole}` : base;
  }
  function checkedDocumentRole(value) {
    return typeof value === 'string' && /^[A-Z][A-Z0-9_]{0,79}$/.test(value) ? value : '';
  }
  async function create() {
    const db = await open();
    const ram = {
      drafts: new Map(),
      templates: new Map(),
      parties: new Map(),
      artifacts: new Map(),
      exportJobs: new Map(),
    };
    function update(store, id, f) {
      if (!db) {
        try {
          let x = f(C.clone(ram[store].get(id) || null));
          if (x) ram[store].set(id, C.clone(x));
          return Promise.resolve(x);
        } catch (e) {
          return Promise.reject(e);
        }
      }
      return new Promise((resolve, reject) => {
        let result, error;
        const tx = db.transaction(store, 'readwrite'),
          table = tx.objectStore(store),
          r = table.get(id);
        r.onsuccess = () => {
          try {
            result = f(r.result || null);
            if (result) table.put(result);
          } catch (e) {
            error = e;
            tx.abort();
          }
        };
        tx.oncomplete = () => resolve(result);
        tx.onerror = tx.onabort = () => reject(error || tx.error || new Error('تعذر التخزين المحلي'));
      });
    }
    function remove(store, id) {
      if (!db) {
        ram[store].delete(id);
        return Promise.resolve(true);
      }
      return new Promise((resolve, reject) => {
        const tx = db.transaction(store, 'readwrite');
        tx.objectStore(store).delete(id);
        tx.oncomplete = () => resolve(true);
        tx.onerror = tx.onabort = () => reject(tx.error || new Error('تعذر الحذف المحلي'));
      });
    }
    function getAll(store) {
      if (!db) return Promise.resolve(C.clone([...ram[store].values()]));
      return new Promise((resolve, reject) => {
        const q = db.transaction(store).objectStore(store).getAll();
        q.onsuccess = () => resolve(q.result);
        q.onerror = () => reject(q.error);
      });
    }
    function load(key) {
      if (!db) return Promise.resolve(C.clone(ram.drafts.get(key) || null));
      return new Promise((resolve, reject) => {
        const q = db.transaction('drafts').objectStore('drafts').get(key);
        q.onsuccess = () => resolve(q.result || null);
        q.onerror = () => reject(q.error);
      });
    }
    async function saveTemplateVersion(title, d, familyId = '', extra = {}) {
      const existing = await getAll('templates');
      const fid = familyId || d?.contractTypeId || C.id();
      const familyVersions = existing.filter((x) => (x.familyId || x.id) === fid);
      const nextVersion = familyVersions.reduce((m, x) => Math.max(m, Number(x.version) || 1), 0) + 1;
      const cleanTplDoc = C.freshTemplate(d);
      const frozenSha256 =
        typeof C.sha256 === 'function'
          ? C.sha256(C.canonical({ familyId: fid, version: nextVersion, title, doc: cleanTplDoc }))
          : '';
      const t = {
        id: C.id(),
        familyId: fid,
        version: nextVersion,
        time: Date.now(),
        title,
        schemaVersion: 1,
        contractTypeId: extra.contractTypeId || cleanTplDoc.contractTypeId || null,
        role: extra.role || 'REFERENCE_COPY',
        masterStyle: extra.masterStyle || cleanTplDoc.docStyle || null,
        frozenSha256,
        doc: cleanTplDoc,
      };
      return update('templates', t.id, () => t);
    }
    async function importTemplate(tplObj) {
      const t = {
        id: tplObj.id || C.id(),
        familyId: tplObj.familyId || tplObj.id || C.id(),
        version: Math.max(1, Number(tplObj.version) || 1),
        time: Number(tplObj.time) || Date.now(),
        title: C.label(tplObj.name || tplObj.title || tplObj.doc?.title || 'قالب مستورد'),
        schemaVersion: 1,
        contractTypeId: tplObj.contractTypeId || tplObj.doc?.contractTypeId || null,
        role: tplObj.role || 'REFERENCE_COPY',
        masterStyle: tplObj.masterStyle || tplObj.doc?.docStyle || null,
        frozenSha256: tplObj.frozenSha256 || '',
        doc: C.freshTemplate(tplObj.doc),
      };
      return update('templates', t.id, () => t);
    }
    async function clearAndPutAllAtomic(storesWithItems) {
      const storeNames = Object.keys(storesWithItems);
      if (!db) {
        const staged = new Map();
        for (const name of storeNames) {
          const nextMap = new Map();
          for (const it of storesWithItems[name]) nextMap.set(it.id, C.clone(it));
          staged.set(name, nextMap);
        }
        for (const [name, nextMap] of staged) {
          ram[name].clear();
          for (const [k, v] of nextMap) ram[name].set(k, v);
        }
        return true;
      }
      return new Promise((resolve, reject) => {
        const tx = db.transaction(storeNames, 'readwrite');
        for (const name of storeNames) {
          const table = tx.objectStore(name);
          table.clear();
          for (const it of storesWithItems[name]) table.put(it);
        }
        tx.oncomplete = () => resolve(true);
        tx.onerror = tx.onabort = () => reject(tx.error || new Error('تعذر استعادة المخزن المحلي بشكل ذري'));
      });
    }
    async function restoreBackup(verifiedPayload, mode = 'merge') {
      const records = verifiedPayload?.records || {};
      const drafts = Array.isArray(records.drafts) ? records.drafts : [];
      const templates = Array.isArray(records.templates) ? records.templates : [];
      const parties = Array.isArray(records.parties) ? records.parties : [];
      const artifacts = Array.isArray(records.artifacts) ? records.artifacts : [];
      const exportJobs = Array.isArray(records.exportJobs) ? records.exportJobs : [];
      if (mode === 'replace') {
        await clearAndPutAllAtomic({ drafts, templates, parties, artifacts, exportJobs });
        return {
          mode: 'replace',
          restoredDrafts: drafts.length,
          restoredParties: parties.length,
          restoredTemplates: templates.length,
          restoredExportJobs: exportJobs.length,
        };
      }
      const existingDrafts = new Map((await getAll('drafts')).map((d) => [d.id, d]));
      const existingTemplates = new Map((await getAll('templates')).map((t) => [t.id, t]));
      const existingParties = new Map((await getAll('parties')).map((p) => [p.id, p]));
      const existingArtifacts = new Map((await getAll('artifacts')).map((a) => [a.id, a]));
      const existingJobs = new Map((await getAll('exportJobs')).map((j) => [j.id, j]));
      let addedDrafts = 0;
      for (const d of drafts) {
        const cloneDraft = C.clone(d);
        if (!existingDrafts.has(cloneDraft.id)) {
          await update('drafts', cloneDraft.id, () => cloneDraft);
          addedDrafts++;
        } else if (JSON.stringify(existingDrafts.get(cloneDraft.id)) !== JSON.stringify(cloneDraft)) {
          const newId = 'restored-' + C.id();
          await update('drafts', newId, () => ({ ...cloneDraft, id: newId }));
          addedDrafts++;
        }
      }
      for (const t of templates) {
        if (!existingTemplates.has(t.id)) await update('templates', t.id, () => C.clone(t));
      }
      for (const p of parties) {
        if (!existingParties.has(p.id)) await update('parties', p.id, () => C.clone(p));
      }
      for (const a of artifacts) {
        if (!existingArtifacts.has(a.id)) await update('artifacts', a.id, () => C.clone(a));
      }
      for (const j of exportJobs) {
        if (!existingJobs.has(j.id)) await update('exportJobs', j.id, () => C.clone(j));
      }
      return {
        mode: 'merge',
        restoredDrafts: addedDrafts,
        restoredParties: parties.length,
        restoredTemplates: templates.length,
        restoredExportJobs: exportJobs.length,
      };
    }
    return {
      persistent: !!db,
      all: async () => (await getAll('drafts')).sort((a, b) => b.time - a.time),
      templates: async () => (await getAll('templates')).sort((a, b) => b.time - a.time),
      addTemplate: (title, d, familyId = '', extra = {}) => saveTemplateVersion(title, d, familyId, extra),
      saveTemplateVersion,
      importTemplate,
      deleteTemplate: (id) => remove('templates', id),
      parties: async () => (await getAll('parties')).sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0)),
      saveParty: (party) => update('parties', party.id, () => C.clone(party)),
      deleteParty: (id) => remove('parties', id),
      load,
      save: (key, d, expected, note, extraMeta = null) =>
        update('drafts', key, (old) => {
          const baseMeta = extraMeta ? C.clone(extraMeta) : C.clone(old?.meta || {});
          const nextDoc = C.clone(d);
          if (baseMeta.partyRoles && Object.keys(baseMeta.partyRoles).length) {
            nextDoc.partyRoles = C.clone(baseMeta.partyRoles);
          }
          const committed = C.commit(old, nextDoc, expected, note, Date.now(), baseMeta);
          const approvals = old?.approvals || [];
          return { ...committed, id: key, meta: committed.meta || baseMeta, approvals };
        }),
      saveMeta: (key, updater, note = 'تحديث بيانات الوثيقة') =>
        update('drafts', key, (old) => {
          if (!old) throw new Error('المستند غير موجود');
          const nextMeta = updater(C.clone(old.meta || {}), old);
          if ((nextMeta?.status || 'DRAFT') !== (old.meta?.status || 'DRAFT')) {
            throw new Error('يجب تغيير حالة المستند عبر انتقال الحالة المصرّح به.');
          }
          const nextDoc = C.clone(old.doc);
          if (nextMeta?.partyRoles && Object.keys(nextMeta.partyRoles).length) {
            nextDoc.partyRoles = C.clone(nextMeta.partyRoles);
          } else {
            delete nextDoc.partyRoles;
          }
          const committed = C.commit(old, nextDoc, old.rev, note, Date.now(), nextMeta);
          return { ...committed, id: key, meta: committed.meta || nextMeta, approvals: old.approvals || [] };
        }),
      transitionState: (key, targetState, actor = '', note = '') =>
        update('drafts', key, (old) => {
          if (!old) throw new Error('المستند غير موجود');
          const next = C.transitionState(old, targetState, actor, note);
          return { ...next, id: key, approvals: old.approvals || [] };
        }),
      approve: (key, rev, reviewer, note = '') =>
        update('drafts', key, (old) => {
          if (!old) throw new Error('المستند غير موجود');
          if (!old.history?.some((h) => h.rev === rev)) throw new Error('المراجعة المطلوبة غير موجودة');
          const approvals = C.clone(old.approvals || []);
          if (approvals.some((a) => a.rev === rev)) {
            throw new Error('هذه المراجعة معتمدة داخليًا بالفعل ولا يُسمح بتعديل الاعتماد.');
          }
          approvals.push({
            rev,
            reviewer: C.label(reviewer) || 'مراجع محلي',
            note: C.label(note),
            at: Date.now(),
            notice: 'اعتماد مراجعة داخلي محلي — لا يمثل توقيعًا رسميًا',
          });
          return { ...old, approvals };
        }),
      record: (key, rev, type, layoutVersion = 'matn-a4-v1', sha256 = '', copyRole = 'standard', documentRole = '') =>
        update('drafts', key, (old) => {
          if (!old || old.rev !== rev) throw new Error('STALE');
          const role = ['original', 'extract'].includes(copyRole) ? copyRole : 'standard';
          const docRole = checkedDocumentRole(documentRole);
          const ev = { rev, type, layoutVersion, sha256, copyRole: role, ...(docRole ? { documentRole: docRole } : {}), time: Date.now() };
          let events = [ev, ...old.events].slice(0, 60);
          return { ...old, events };
        }),
      recordArtifact: async (key, rev, type, layoutVersion = 'matn-a4-v1', sha256 = '', copyRole = 'standard', documentRole = '') => {
        const role = ['original', 'extract'].includes(copyRole) ? copyRole : 'standard';
        const docRole = checkedDocumentRole(documentRole);
        const aid = artifactKey(key, rev, type, layoutVersion, role, docRole);
        return update('artifacts', aid, (old) =>
          old || {
            id: aid, key, rev, type, layoutVersion, copyRole: role,
            ...(docRole ? { documentRole: docRole } : {}), sha256, at: Date.now(),
          },
        );
      },
      enqueueExportJob: async (key, rev, type, layoutVersion = 'matn-a4-v1', copyRole = 'standard', details = {}) => {
        const role = ['original', 'extract'].includes(copyRole) ? copyRole : 'standard';
        const documentRole = checkedDocumentRole(details?.documentRole);
        const jid = artifactKey(key, rev, type, layoutVersion, role, documentRole);
        return update('exportJobs', jid, (old) => {
          if (old && old.status === 'completed') return old;
          return {
            id: jid,
            key,
            rev,
            type,
            layoutVersion,
            copyRole: role,
            ...(documentRole ? { documentRole } : {}),
            ...(details?.sourceDoc ? { sourceDoc: C.cleanProject(details.sourceDoc) } : {}),
            ...(details?.sourceMeta && typeof details.sourceMeta === 'object'
              ? { sourceMeta: C.clone(details.sourceMeta) }
              : {}),
            ...(Number.isFinite(Number(details?.sourceTime)) ? { sourceTime: Number(details.sourceTime) } : {}),
            status: 'pending',
            startedAt: Date.now(),
            sha256: '',
            error: '',
          };
        });
      },
      completeExportJob: async (jid, sha256 = '') => {
        const completed = await update('exportJobs', jid, (old) => {
          if (!old) return null;
          const { sourceDoc: _sourceDoc, sourceMeta: _sourceMeta, ...compact } = old;
          return { ...compact, status: 'completed', sha256, completedAt: Date.now(), error: '' };
        });
        if (completed && sha256) {
          await update('artifacts', completed.id, (old) =>
            old || {
              id: completed.id,
              key: completed.key,
              rev: completed.rev,
              type: completed.type,
              layoutVersion: completed.layoutVersion,
              copyRole: completed.copyRole,
              ...(completed.documentRole ? { documentRole: completed.documentRole } : {}),
              sha256,
              at: Date.now(),
            },
          );
        }
        return completed;
      },
      failExportJob: (jid, message = '') =>
        update('exportJobs', jid, (old) =>
          old ? { ...old, status: 'failed', error: String(message || 'تعذر الإخراج'), failedAt: Date.now() } : null,
        ),
      pendingExportJobs: async () =>
        (await getAll('exportJobs'))
          .filter((j) => j.status !== 'completed')
          .sort((a, b) => (b.startedAt || 0) - (a.startedAt || 0)),
      allExportJobs: () => getAll('exportJobs'),
      dismissExportJob: (jid) => remove('exportJobs', jid),
      artifacts: () => getAll('artifacts'),
      restoreBackup,
    };
  }
  global.MatnStore = { create };
})(globalThis);
