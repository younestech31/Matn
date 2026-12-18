/* Matn — Unified StorageAdapter interface (M26).
   Decouples core/session/UI logic from the underlying storage backend (local IndexedDB/memory or future LAN office adapter). */
(function (root, factory) {
  let core = null;
  if (typeof module === 'object' && module.exports) {
    core = require('./core.js');
  } else {
    core = root.MatnCore;
  }
  const api = factory(core);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnStorageAdapter = api;
})(globalThis, function (C) {
  'use strict';

  const REQUIRED_METHODS = [
    'all',
    'load',
    'save',
    'saveMeta',
    'transitionState',
    'approve',
    'record',
    'recordArtifact',
    'enqueueExportJob',
    'completeExportJob',
    'failExportJob',
    'dismissExportJob',
    'pendingExportJobs',
    'allExportJobs',
    'templates',
    'saveTemplateVersion',
    'importTemplate',
    'deleteTemplate',
    'parties',
    'saveParty',
    'deleteParty',
    'artifacts',
    'restoreBackup',
  ];

  function assertAdapterContract(adapter) {
    if (!adapter || typeof adapter !== 'object') {
      throw new Error('كائن StorageAdapter غير صالح.');
    }
    for (const name of REQUIRED_METHODS) {
      if (typeof adapter[name] !== 'function') {
        throw new Error(`StorageAdapter يفتقد الدالة المطلوبة: ${name}`);
      }
    }
    return adapter;
  }

  function createLocalAdapter(store) {
    if (!store) throw new Error('يلزم تمرير مخزن محلي إلى createLocalAdapter.');
    const adapter = {
      kind: store.persistent ? 'indexeddb' : 'memory',
      mode: 'standalone',
      persistent: !!store.persistent,
      capabilities: Object.freeze({
        offline: true,
        multiWindowStaleCheck: !!store.persistent,
        atomicBackupRestore: true,
        lanSync: false,
      }),
      all: () => store.all(),
      load: (key) => store.load(key),
      save: (key, doc, expected, note, extraMeta) => store.save(key, doc, expected, note, extraMeta),
      saveMeta: (key, updater, note) => store.saveMeta(key, updater, note),
      transitionState: (key, targetState, actor, note) =>
        store.transitionState(key, targetState, actor, note),
      approve: (key, rev, reviewer, note) => store.approve(key, rev, reviewer, note),
      record: (key, rev, type, layoutVersion, sha256, copyRole, documentRole) =>
        store.record(key, rev, type, layoutVersion, sha256, copyRole, documentRole),
      recordArtifact: (key, rev, type, layoutVersion, sha256, copyRole, documentRole) =>
        typeof store.recordArtifact === 'function'
          ? store.recordArtifact(key, rev, type, layoutVersion, sha256, copyRole, documentRole)
          : Promise.resolve(null),
      enqueueExportJob: (key, rev, type, layoutVersion, copyRole, details) =>
        typeof store.enqueueExportJob === 'function'
          ? store.enqueueExportJob(key, rev, type, layoutVersion, copyRole, details)
          : Promise.resolve(null),
      completeExportJob: (jobId, sha256) =>
        typeof store.completeExportJob === 'function'
          ? store.completeExportJob(jobId, sha256)
          : Promise.resolve(null),
      failExportJob: (jobId, errMsg) =>
        typeof store.failExportJob === 'function'
          ? store.failExportJob(jobId, errMsg)
          : Promise.resolve(null),
      dismissExportJob: (jobId) =>
        typeof store.dismissExportJob === 'function' ? store.dismissExportJob(jobId) : Promise.resolve(true),
      pendingExportJobs: () =>
        typeof store.pendingExportJobs === 'function' ? store.pendingExportJobs() : Promise.resolve([]),
      allExportJobs: () =>
        typeof store.allExportJobs === 'function' ? store.allExportJobs() : Promise.resolve([]),
      templates: () => store.templates(),
      saveTemplateVersion: (title, doc, familyId, extra) =>
        store.saveTemplateVersion(title, doc, familyId, extra),
      importTemplate: (tplObj) => store.importTemplate(tplObj),
      deleteTemplate: (id) => store.deleteTemplate(id),
      parties: () => store.parties(),
      saveParty: (party) => store.saveParty(party),
      deleteParty: (id) => store.deleteParty(id),
      artifacts: () => store.artifacts(),
      restoreBackup: (payload, mode) => store.restoreBackup(payload, mode),
    };
    return assertAdapterContract(adapter);
  }

  /* Generic transport-backed StorageAdapter contract for future local SQLite IPC or LAN office server (M7).
     Uses an injected invoke(op, params) transport so core/editor stay network-free in standalone mode. */
  function createTransportAdapter(invoke, options = {}) {
    if (typeof invoke !== 'function') {
      throw new Error('يلزم توفير دالة نقل صالحة لـ createTransportAdapter.');
    }
    const call = (op, params = {}) => Promise.resolve(invoke(op, C ? C.clone(params) : params));
    const adapter = {
      kind: options.kind || 'transport',
      mode: options.mode || 'lan-optional',
      persistent: options.persistent !== false,
      capabilities: Object.freeze({
        offline: !!options.offline,
        multiWindowStaleCheck: true,
        atomicBackupRestore: true,
        lanSync: options.mode === 'lan-optional',
      }),
      all: () => call('drafts.all'),
      load: (key) => call('drafts.load', { key }),
      save: (key, doc, expected, note, extraMeta) =>
        call('drafts.save', { key, doc, expected, note, extraMeta }),
      saveMeta: async (key, updater, note) => {
        if (typeof updater === 'function') {
          const current = await call('drafts.load', { key });
          const nextMeta = updater(C ? C.clone((current && current.meta) || {}) : (current && current.meta) || {});
          return call('drafts.saveMeta', { key, meta: nextMeta, note });
        }
        return call('drafts.saveMeta', { key, meta: updater, note });
      },
      transitionState: (key, targetState, actor, note) =>
        call('drafts.transitionState', { key, targetState, actor, note }),
      approve: (key, rev, reviewer, note) => call('drafts.approve', { key, rev, reviewer, note }),
      record: (key, rev, type, layoutVersion, sha256, copyRole, documentRole) =>
        call('exports.record', { key, rev, type, layoutVersion, sha256, copyRole, documentRole }),
      recordArtifact: (key, rev, type, layoutVersion, sha256, copyRole, documentRole) =>
        call('exports.recordArtifact', { key, rev, type, layoutVersion, sha256, copyRole, documentRole }),
      enqueueExportJob: (key, rev, type, layoutVersion, copyRole, details) =>
        call('exports.enqueue', { key, rev, type, layoutVersion, copyRole, details }),
      completeExportJob: (jobId, sha256) => call('exports.complete', { jobId, sha256 }),
      failExportJob: (jobId, errMsg) => call('exports.fail', { jobId, errMsg }),
      dismissExportJob: (jobId) => call('exports.dismiss', { jobId }),
      pendingExportJobs: () => call('exports.pending'),
      allExportJobs: () => call('exports.allJobs'),
      templates: () => call('templates.all'),
      saveTemplateVersion: (title, doc, familyId, extra) =>
        call('templates.saveVersion', { title, doc, familyId, extra }),
      importTemplate: (tplObj) => call('templates.import', { tplObj }),
      deleteTemplate: (id) => call('templates.delete', { id }),
      parties: () => call('parties.all'),
      saveParty: (party) => call('parties.save', { party }),
      deleteParty: (id) => call('parties.delete', { id }),
      artifacts: () => call('artifacts.all'),
      restoreBackup: (payload, mode) => call('backup.restore', { payload, mode }),
    };
    return assertAdapterContract(adapter);
  }

  return {
    REQUIRED_METHODS: Object.freeze([...REQUIRED_METHODS]),
    assertAdapterContract,
    createLocalAdapter,
    createTransportAdapter,
  };
});
