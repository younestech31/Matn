/* A single editor session: staged edits and undo are distinct from persisted revisions.
   Storage performs the expected-revision check in the same transaction as the write. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(require('./core.js'));
  else root.MatnSession = factory(root.MatnCore);
})(globalThis, function (C) {
  'use strict';
  function create(store, { status = () => {}, failure = () => {}, delay = 800 } = {}) {
    let record = null,
      doc = null,
      pending = false,
      lock = null,
      timer = null,
      version = 0,
      why = '',
      stale = false,
      lastError = '';
    let undo = [],
      redo = [],
      lastKey = '',
      lastAt = 0;
    function info() {
      return {
        id: record?.id,
        rev: record?.rev || 0,
        dirty: pending,
        saving: !!lock,
        stale,
        lastError,
        canUndo: !!undo.length,
        canRedo: !!redo.length,
        persistent: store.persistent,
      };
    }
    const notify = () => status(info());
    function open(r) {
      if (lock) throw new Error('انتظر اكتمال الحفظ أولًا');
      clearTimeout(timer);
      record = r;
      doc = C.clone(r.doc);
      undo = [];
      redo = [];
      lastKey = '';
      pending = false;
      stale = false;
      lastError = '';
      version++;
      notify();
    }
    async function start(d, note = 'إنشاء المستند', initialMeta = null) {
      if (lock) await lock;
      const next = await store.save(C.id(), d, 0, note, initialMeta);
      open(next);
      return next;
    }
    function schedule(reason) {
      why = reason;
      pending = true;
      version++;
      lastError = '';
      clearTimeout(timer);
      notify();
      if (stale) return;
      timer = setTimeout(() => {
        flush().catch(failure);
      }, delay);
    }
    function edit(fn, note, group = '') {
      const next = C.clone(doc),
        nextDoc = C.cleanProject(fn(next) || next);
      if (JSON.stringify(doc) === JSON.stringify(nextDoc)) return false;
      const now = Date.now();
      if (!group || group !== lastKey || now - lastAt > 760) {
        undo.push(doc);
        if (undo.length > 65) undo.shift();
      }
      redo = [];
      lastKey = group;
      lastAt = now;
      doc = nextDoc;
      schedule(note);
      return true;
    }
    function rewind(forward = false) {
      const stack = forward ? redo : undo;
      if (!stack.length) return false;
      (forward ? undo : redo).push(doc);
      doc = stack.pop();
      lastKey = '';
      schedule(forward ? 'إعادة تعديل' : 'تراجع');
      return true;
    }
    function error(e) {
      if (e.message === 'STALE') stale = true;
      lastError = e.message || 'تعذّر الحفظ';
      notify();
      throw e;
    }
    async function write() {
      while (pending) {
        const captured = version,
          expected = record.rev;
        const saved = await store.save(record.id, doc, expected, why);
        record = saved;
        if (version === captured) {
          pending = false;
          lastKey = '';
          lastError = '';
        }
      }
      return record;
    }
    async function flush() {
      clearTimeout(timer);
      if (stale) throw new Error('STALE');
      if (lock) return lock;
      if (!pending) return record;
      lock = write()
        .catch(error)
        .finally(() => {
          lock = null;
          notify();
        });
      notify();
      return lock;
    }
    async function verified() {
      const r = await flush();
      if (!r) throw new Error('لا توجد مسودة');
      const current = await store.load(r.id);
      if (!current || current.rev !== r.rev) return error(new Error('STALE'));
      if (pending || record.rev !== r.rev || record.id !== r.id)
        throw new Error('تغيّر النصّ أثناء التحضير؛ حاول من جديد.');
      record = current;
      return record;
    }
    async function beginExport(pin, kind, copyRole = 'standard', details = {}) {
      if (stale || pending || pin.id !== record.id || pin.revision !== record.rev)
        throw new Error('تغيّرت المراجعة؛ أعد فتح المعاينة.');
      const lv = pin.layoutVersion || 'matn-a4-v1';
      if (store.enqueueExportJob) {
        const snapshotDetails = {
          ...details,
          sourceDoc: C.clone(record.doc),
          sourceMeta: C.clone(record.meta || {}),
          sourceTime: Number(record.time) || 0,
        };
        return store.enqueueExportJob(pin.id, pin.revision, kind, lv, copyRole, snapshotDetails);
      }
      return null;
    }
    async function receipt(pin, kind, sha256 = '', copyRole = 'standard', jobId = '') {
      const lv = pin.layoutVersion || 'matn-a4-v1';
      const documentRole = pin.documentRole || '';
      const stillCurrent = () => !stale && !pending && pin.id === record?.id && pin.revision === record?.rev;
      if (!stillCurrent()) {
        if (jobId && store.completeExportJob) {
          await store.completeExportJob(jobId, sha256);
          return record;
        }
        throw new Error('تغيّرت المراجعة؛ أعد فتح المعاينة.');
      }
      let next;
      try {
        next = await store.record(pin.id, pin.revision, kind, lv, sha256, copyRole, documentRole);
      } catch (err) {
        if (jobId && store.completeExportJob && err?.message === 'STALE') {
          await store.completeExportJob(jobId, sha256);
          return record;
        }
        error(err);
      }
      if (jobId && store.completeExportJob) await store.completeExportJob(jobId, sha256);
      else if (store.recordArtifact && sha256)
        await store.recordArtifact(pin.id, pin.revision, kind, lv, sha256, copyRole, documentRole);
      if (record.id === next.id && record.rev === next.rev) record = next;
      return next;
    }
    async function updateMeta(updater, note = 'تحديث بيانات الوثيقة') {
      const r = await verified();
      const next = await store.saveMeta(r.id, updater, note);
      record = next;
      doc = C.clone(next.doc);
      notify();
      return next;
    }
    async function transitionState(targetState, actor = '', note = '') {
      const r = await verified();
      const next = await store.transitionState(r.id, targetState, actor, note);
      record = next;
      doc = C.clone(next.doc);
      notify();
      return next;
    }
    async function approve(rev, reviewer, note = '') {
      const r = await verified();
      const next = await store.approve(r.id, rev, reviewer, note);
      record = next;
      return next;
    }
    return {
      open,
      start,
      info,
      edit,
      rewind,
      flush,
      verified,
      beginExport,
      receipt,
      updateMeta,
      transitionState,
      approve,
      get doc() {
        return doc;
      },
      get record() {
        return record;
      },
    };
  }
  return { create };
});
