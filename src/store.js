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
        const q = indexedDB.open('Matn_Studio_v1', 2);
        q.onupgradeneeded = () => {
          for (const s of ['drafts', 'templates', 'parties', 'artifacts']) {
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
  async function create() {
    const db = await open();
    const ram = { drafts: new Map(), templates: new Map(), parties: new Map(), artifacts: new Map() };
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
    async function saveTemplateVersion(title, d, familyId = '') {
      const existing = await getAll('templates');
      const fid = familyId || C.id();
      const familyVersions = existing.filter((x) => (x.familyId || x.id) === fid);
      const nextVersion = familyVersions.reduce((m, x) => Math.max(m, Number(x.version) || 1), 0) + 1;
      const t = {
        id: C.id(),
        familyId: fid,
        version: nextVersion,
        time: Date.now(),
        title,
        schemaVersion: 1,
        doc: C.freshTemplate(d),
      };
      return update('templates', t.id, () => t);
    }
    return {
      persistent: !!db,
      all: async () => (await getAll('drafts')).sort((a, b) => b.time - a.time),
      templates: async () => (await getAll('templates')).sort((a, b) => b.time - a.time),
      addTemplate: (title, d, familyId = '') => saveTemplateVersion(title, d, familyId),
      saveTemplateVersion,
      parties: async () => (await getAll('parties')).sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0)),
      saveParty: (party) => update('parties', party.id, () => C.clone(party)),
      deleteParty: (id) => remove('parties', id),
      load,
      save: (key, d, expected, note, extraMeta = null) =>
        update('drafts', key, (old) => {
          const committed = C.commit(old, d, expected, note);
          const meta = extraMeta ? C.clone(extraMeta) : old?.meta || {};
          const approvals = old?.approvals || [];
          return { ...committed, id: key, meta, approvals };
        }),
      saveMeta: (key, updater) =>
        update('drafts', key, (old) => {
          if (!old) throw new Error('المستند غير موجود');
          const nextMeta = updater(C.clone(old.meta || {}), old);
          return { ...old, meta: nextMeta };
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
      record: (key, rev, type, layoutVersion = 'matn-a4-v1', sha256 = '') =>
        update('drafts', key, (old) => {
          if (!old || old.rev !== rev) throw new Error('STALE');
          let events = [{ rev, type, layoutVersion, sha256, time: Date.now() }, ...old.events].slice(0, 60);
          return { ...old, events };
        }),
      recordArtifact: async (key, rev, type, layoutVersion, sha256) => {
        const aid = `${key}:${rev}:${type}:${layoutVersion}`;
        return update('artifacts', aid, (old) => old || { id: aid, key, rev, type, layoutVersion, sha256, at: Date.now() });
      },
      artifacts: () => getAll('artifacts'),
    };
  }
  global.MatnStore = { create };
})(globalThis);
