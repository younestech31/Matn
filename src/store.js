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
        const q = indexedDB.open('Matn_Studio_v1', 1);
        q.onupgradeneeded = () => {
          for (const s of ['drafts', 'templates']) q.result.createObjectStore(s, { keyPath: 'id' });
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
    const ram = { drafts: new Map(), templates: new Map() };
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
    return {
      persistent: !!db,
      all: async () => (await getAll('drafts')).sort((a, b) => b.time - a.time),
      templates: async () => (await getAll('templates')).sort((a, b) => b.time - a.time),
      addTemplate: (title, d) => {
        const t = { id: C.id(), time: Date.now(), title, doc: C.freshTemplate(d) };
        return update('templates', t.id, () => t);
      },
      load,
      save: (key, d, expected, note) =>
        update('drafts', key, (old) => ({ ...C.commit(old, d, expected, note), id: key })),
      record: (key, rev, type) =>
        update('drafts', key, (old) => {
          if (!old || old.rev !== rev) throw new Error('STALE');
          let events = [{ rev, type, time: Date.now() }, ...old.events].slice(0, 60);
          return { ...old, events };
        }),
    };
  }
  global.MatnStore = { create };
})(globalThis);
