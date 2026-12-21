(function (g) {
  'use strict';

  function makeFeatures(ctx) {
    const mods = g.MatnFeatureModules || {};
    return {
      openClauseModal: (pos, clause) => mods.openClauseModal(ctx, pos, clause),
      openClauseRuleModal: (pos, clause) => mods.openClauseRuleModal(ctx, pos, clause),
      openVarPropertiesModal: (varObj) => mods.openVarPropertiesModal(ctx, varObj),
      openSnapshotDiffModal: (fromRev) => mods.openSnapshotDiffModal(ctx, fromRev),
      openGrammarModal: () => mods.openGrammarModal(ctx),
      openLinguistModal: () => mods.openLinguistModal(ctx),
      openPartiesModal: () => mods.openPartiesModal(ctx),
      triggerDocxImport: () => mods.triggerDocxImport(ctx),
      handleDocxImportFile: (file) => mods.handleDocxImportFile(ctx, file),
      openSaveModelModal: (onSaved) => mods.openSaveModelModal(ctx, onSaved),
      openModelEditorModal: (modele, onSaved) => mods.openModelEditorModal(ctx, modele, onSaved),
      openClauseLibraryModal: () => mods.openClauseLibraryModal(ctx),
      openBackupModal: () => mods.openBackupModal(ctx),
      handleBackupVerifyFile: (file) => mods.handleBackupVerifyFile(file),
    };
  }

  g.createMatnFeatures = makeFeatures;
})(globalThis);
