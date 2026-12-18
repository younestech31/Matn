/* Matn — Declarative Domain Catalog, Document Roles, Versioning, & Portable Templates.
   Zero external dependencies; consumes JSON catalogs in src/domain/. */
(function (root, factory) {
  let core = null;
  let grammar = null;
  if (typeof module === 'object' && module.exports) {
    core = require('./core.js');
    try {
      grammar = require('./grammar.js');
    } catch {
      grammar = null;
    }
  } else {
    core = root.MatnCore;
    grammar = root.MatnGrammar || null;
  }
  const api = factory(core, grammar, root);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnDomain = api;
})(globalThis, function (C, G, root) {
  'use strict';

  function loadRawDomain() {
    if (root.__MATN_DOMAIN__) {
      return C.clone(root.__MATN_DOMAIN__);
    }
    if (typeof require === 'function') {
      return {
        contractTypes: C.clone(require('./domain/contract-types.json')),
        clauses: C.clone(require('./domain/clauses.json')),
        variables: C.clone(require('./domain/variables.json')),
        docRoles: C.clone(require('./domain/doc-roles.json')),
      };
    }
    return { contractTypes: [], clauses: [], variables: [], docRoles: [] };
  }

  const raw = loadRawDomain();
  const state = {
    contractTypes: Array.isArray(raw.contractTypes) ? raw.contractTypes : [],
    clauses: Array.isArray(raw.clauses) ? raw.clauses : [],
    variables: Array.isArray(raw.variables) ? raw.variables : [],
    docRoles: Array.isArray(raw.docRoles) ? raw.docRoles : [],
  };

  function die(msg) {
    throw new Error(msg);
  }

  function listContractTypes(opts = {}) {
    const items = state.contractTypes.map((x) => C.clone(x));
    return opts.includeLab === false ? items.filter((x) => x.category !== 'lab') : items;
  }

  function getContractType(typeId) {
    const found = state.contractTypes.find((x) => x.contractTypeId === typeId);
    return found ? C.clone(found) : null;
  }

  function listClauses(typeId = null) {
    if (!typeId) return state.clauses.map((x) => C.clone(x));
    const ct = getContractType(typeId);
    if (!ct) return [];
    const prefix = typeId.toUpperCase() + '.';
    return state.clauses
      .filter((c) => ct.clauseCodes.includes(c.clauseCode) || c.clauseCode.startsWith(prefix))
      .map((x) => C.clone(x));
  }

  function getClause(clauseCode) {
    const found = state.clauses.find((x) => x.clauseCode === clauseCode);
    return found ? C.clone(found) : null;
  }

  function effectiveVariables(typeId, roleId = 'ORIGINAL') {
    const vars = state.variables.filter(
      (v) => Array.isArray(v.usedIn) && v.usedIn.includes(typeId),
    );
    return vars.map((v) => {
      const ov = (v.roleOverrides && v.roleOverrides[roleId]) || {};
      return {
        key: v.key,
        label: (v.labelByType && v.labelByType[typeId]) || v.label,
        kind: v.kind,
        group: (v.groupByType && v.groupByType[typeId]) || v.group || 'أخرى',
        required: typeof ov.required === 'boolean' ? ov.required : !!v.required,
        redact: !!ov.redact,
        sampleValue: v.sampleValue || '',
      };
    });
  }

  function validateContractTypeInput(obj) {
    if (!obj || typeof obj !== 'object') die('تعريف نوع العقد غير صالح');
    const contractType = obj.contractType || obj;
    if (
      typeof contractType.contractTypeId !== 'string' ||
      !/^[a-z][a-z0-9_]{1,60}$/.test(contractType.contractTypeId)
    ) {
      die('معرّف نوع العقد (contractTypeId) غير صالح');
    }
    if (typeof contractType.title !== 'string' || !contractType.title.trim()) {
      die('عنوان نوع العقد مطلوب');
    }
    if (!Array.isArray(contractType.clauseCodes) || !contractType.clauseCodes.length) {
      die('يجب أن يحتوي نوع العقد على clauseCodes واحد على الأقل');
    }
    const clauses = Array.isArray(obj.clauses) ? obj.clauses : [];
    const variables = Array.isArray(obj.variables) ? obj.variables : [];
    for (const c of clauses) {
      if (!c.clauseCode || !c.title || typeof c.text !== 'string') {
        die('تعريف البند غير مكتمل في JSON');
      }
    }
    for (const v of variables) {
      if (!v.key || !v.label || !Object.hasOwn(C.types, v.kind)) {
        die('تعريف المتغيّر غير صالح في JSON');
      }
    }
    return { contractType: C.clone(contractType), clauses: C.clone(clauses), variables: C.clone(variables) };
  }

  function registerContractTypeJson(rawInput) {
    const parsed = typeof rawInput === 'string' ? JSON.parse(rawInput) : rawInput;
    const { contractType, clauses, variables } = validateContractTypeInput(parsed);
    const typeId = contractType.contractTypeId;

    for (const c of clauses) {
      const idx = state.clauses.findIndex((x) => x.clauseCode === c.clauseCode);
      const entry = {
        sectionId: c.sectionId || c.clauseCode.split('.').pop().toLowerCase(),
        align: c.align || 'right',
        isMandatory: c.isMandatory !== false,
        legalBasis: c.legalBasis || '',
        sensitivity: c.sensitivity || 'normal',
        variables: Array.isArray(c.variables) ? c.variables : [],
        version: Number(c.version) || 1,
        ...c,
      };
      if (idx >= 0) state.clauses[idx] = entry;
      else state.clauses.push(entry);
    }

    for (const v of variables) {
      const idx = state.variables.findIndex((x) => x.key === v.key);
      if (idx >= 0) {
        const existing = state.variables[idx];
        const used = new Set([...(existing.usedIn || []), ...(v.usedIn || [typeId])]);
        existing.usedIn = [...used];
        if (v.roleOverrides) {
          existing.roleOverrides = { ...(existing.roleOverrides || {}), ...v.roleOverrides };
        }
        if (v.label && v.label !== existing.label) {
          existing.labelByType = { ...(existing.labelByType || {}), [typeId]: v.label };
        }
        if (v.group && v.group !== existing.group) {
          existing.groupByType = { ...(existing.groupByType || {}), [typeId]: v.group };
        }
      } else {
        state.variables.push({
          ...v,
          required: v.required !== false,
          usedIn: Array.isArray(v.usedIn) && v.usedIn.length ? v.usedIn : [typeId],
          roleOverrides: v.roleOverrides || {},
        });
      }
    }

    // Check all clauseCodes resolve
    for (const code of contractType.clauseCodes) {
      if (!state.clauses.some((c) => c.clauseCode === code)) {
        die('البند المشار إليه غير موجود في الكتالوج: ' + code);
      }
    }

    const ctEntry = {
      shortLabel: contractType.title,
      description: contractType.description || '',
      icon: contractType.icon || 'doc',
      category: contractType.category || 'standard',
      defaultTitle: contractType.defaultTitle || contractType.title,
      isSample: !!contractType.isSample,
      defaultRole: contractType.defaultRole || 'ORIGINAL',
      tariffClass: contractType.tariffClass || 'TARIFF_CUSTOM_00',
      tariffNote: contractType.tariffNote || '',
      deadlines: contractType.deadlines || { editToDepositDays: 30, depositToPublishDays: 0, notice: '' },
      requiredDocuments: Array.isArray(contractType.requiredDocuments) ? contractType.requiredDocuments : [],
      ...contractType,
    };
    const existingIdx = state.contractTypes.findIndex((x) => x.contractTypeId === typeId);
    if (existingIdx >= 0) state.contractTypes[existingIdx] = ctEntry;
    else state.contractTypes.push(ctEntry);
    return C.clone(ctEntry);
  }

  function buildDraftFromType(typeId, roleId = null) {
    const ct = getContractType(typeId);
    if (!ct) die('نوع عقد غير معروف: ' + typeId);
    const activeRole = roleId || ct.defaultRole || 'ORIGINAL';
    const sections = [];
    const referencedKeys = new Set();
    const usedIds = new Set();

    for (const code of ct.clauseCodes) {
      const clause = getClause(code);
      if (!clause) die('بند مفقود: ' + code);
      let sid = clause.sectionId || code.split('.').pop().toLowerCase();
      while (usedIds.has(sid)) sid = sid + '_' + (usedIds.size + 1);
      usedIds.add(sid);
      sections.push({
        id: sid,
        clauseCode: clause.clauseCode,
        title: clause.title,
        text: clause.text,
        align: clause.align || 'right',
      });
      for (const s of C.slots(clause.text)) referencedKeys.add(s.key);
      for (const k of clause.variables || []) referencedKeys.add(k);
    }

    const catalogVars = effectiveVariables(typeId, activeRole);
    const varByKey = new Map(catalogVars.map((v) => [v.key, v]));
    // Also check any global variable used in referencedKeys
    for (const key of referencedKeys) {
      if (!varByKey.has(key)) {
        const gv = state.variables.find((x) => x.key === key);
        if (gv) {
          const ov = (gv.roleOverrides && gv.roleOverrides[activeRole]) || {};
          varByKey.set(key, {
            key: gv.key,
            label: (gv.labelByType && gv.labelByType[typeId]) || gv.label,
            kind: gv.kind,
            group: (gv.groupByType && gv.groupByType[typeId]) || gv.group || 'أخرى',
            required: typeof ov.required === 'boolean' ? ov.required : !!gv.required,
            sampleValue: gv.sampleValue || '',
          });
        }
      }
    }

    const fields = [];
    for (const v of varByKey.values()) {
      fields.push({
        id: v.key,
        label: v.label,
        kind: v.kind,
        group: v.group,
        required: !!v.required,
        value: ct.isSample ? v.sampleValue || '' : '',
      });
    }

    const roleObj = getDocumentRole(activeRole);
    const draft = {
      title: ct.defaultTitle || ct.title,
      ref: ct.contractTypeId === 'sale_sample' ? 'MTN-2026-001' : '',
      sample: !!ct.isSample,
      contractTypeId: ct.contractTypeId,
      fields,
      sections,
    };
    if (roleObj?.masterStyle) {
      draft.docStyle = C.clone(roleObj.masterStyle);
    }
    return C.cleanProject(draft);
  }

  /* ── W2: Template Compatibility & Non-Destructive Upgrade ── */
  function templateCompatibilityReport(doc, currentMeta = {}, allTemplates = []) {
    if (!doc) return { hasUpdate: false, currentVersion: 1, latestTemplate: null, newClauses: [], newVariables: [] };
    const familyId = currentMeta.templateFamilyId || doc.contractTypeId || null;
    const currentVersion = Number(currentMeta.templateVersion) || 1;
    const candidates = (allTemplates || []).filter((t) => {
      if (!t || !t.doc) return false;
      if (familyId && (t.familyId === familyId || t.doc.contractTypeId === familyId)) return true;
      return !familyId && currentMeta.templateId && t.familyId === currentMeta.templateId;
    });
    if (!candidates.length) {
      return { hasUpdate: false, currentVersion, latestTemplate: null, newClauses: [], newVariables: [] };
    }
    candidates.sort((a, b) => (Number(b.version) || 1) - (Number(a.version) || 1));
    const latest = candidates[0];
    const latestVersion = Number(latest.version) || 1;
    if (latestVersion <= currentVersion) {
      return { hasUpdate: false, currentVersion, latestTemplate: null, newClauses: [], newVariables: [] };
    }

    const existingCodes = new Set(doc.sections.map((s) => s.clauseCode).filter(Boolean));
    const existingIds = new Set(doc.sections.map((s) => s.id));
    const existingTitles = new Set(doc.sections.map((s) => C.label(s.title)));
    const existingFieldIds = new Set(doc.fields.map((f) => f.id));

    const newClauses = (latest.doc.sections || []).filter((s) => {
      if (s.clauseCode && existingCodes.has(s.clauseCode)) return false;
      if (existingIds.has(s.id) || existingTitles.has(C.label(s.title))) return false;
      return true;
    });
    const newVariables = (latest.doc.fields || []).filter((f) => !existingFieldIds.has(f.id));

    return {
      hasUpdate: true,
      currentVersion,
      latestVersion,
      latestTemplate: C.clone(latest),
      newClauses: C.clone(newClauses),
      newVariables: C.clone(newVariables),
      existingPreserved: doc.sections.length,
    };
  }

  function upgradeDraftFromTemplate(doc, currentMeta = {}, targetTemplate) {
    if (!targetTemplate || !targetTemplate.doc) die('القالب الهدف غير صالح للترقية');
    const nextDoc = C.clone(doc);
    const existingCodes = new Set(nextDoc.sections.map((s) => s.clauseCode).filter(Boolean));
    const existingIds = new Set(nextDoc.sections.map((s) => s.id));
    const existingTitles = new Set(nextDoc.sections.map((s) => C.label(s.title)));
    const existingFieldIds = new Set(nextDoc.fields.map((f) => f.id));
    const existingLabels = new Set(nextDoc.fields.map((f) => C.label(f.label)));

    const addedFields = [];
    for (const f of targetTemplate.doc.fields || []) {
      if (!existingFieldIds.has(f.id) && !existingLabels.has(C.label(f.label))) {
        const nf = C.clone(f);
        nf.value = '';
        nextDoc.fields.push(nf);
        existingFieldIds.add(nf.id);
        existingLabels.add(C.label(nf.label));
        addedFields.push(nf);
      }
    }

    const addedSections = [];
    for (const s of targetTemplate.doc.sections || []) {
      if (s.clauseCode && existingCodes.has(s.clauseCode)) continue;
      if (existingIds.has(s.id) || existingTitles.has(C.label(s.title))) continue;
      const ns = C.clone(s);
      nextDoc.sections.push(ns);
      if (ns.clauseCode) existingCodes.add(ns.clauseCode);
      existingIds.add(ns.id);
      existingTitles.add(C.label(ns.title));
      addedSections.push(ns);
    }

    const nextMeta = {
      ...C.clone(currentMeta || {}),
      templateId: targetTemplate.id,
      templateFamilyId: targetTemplate.familyId || targetTemplate.id,
      templateVersion: Number(targetTemplate.version) || 1,
    };
    return {
      doc: C.cleanProject(nextDoc),
      meta: nextMeta,
      addedSections,
      addedFields,
    };
  }

  /* ── W3: 15 Document Roles, Draft Guards & Redaction Before snap() ── */
  function listDocumentRoles() {
    return state.docRoles.map((x) => C.clone(x));
  }

  function getDocumentRole(roleId) {
    if (!roleId) return null;
    const direct = state.docRoles.find((x) => x.roleId === roleId);
    if (direct) return C.clone(direct);
    const byLegacy = state.docRoles.find((x) => x.legacyCopyRole === roleId);
    return byLegacy ? C.clone(byLegacy) : null;
  }

  function canExportRole(status = 'DRAFT', roleId = 'ORIGINAL', mode = 'draft') {
    const role = getDocumentRole(roleId);
    if (!role) return { ok: false, reason: 'دور وثيقة غير معروف: ' + roleId };
    const st = status || 'DRAFT';
    if (st === 'DRAFT' && role.requiresNonDraft) {
      return {
        ok: false,
        reason: `يُمنع إصدار «${role.title}» (${role.roleId}) أثناء حالة المسودة (DRAFT). انتقل إلى VALIDATED أو SIGNED أولًا.`,
      };
    }
    if (st === 'DRAFT' && mode === 'final') {
      return {
        ok: false,
        reason: 'يُمنع التصدير النهائي في حالة المسودة (DRAFT). التصدير المتاح للمسودة هو مسودة مراجعة فقط.',
      };
    }
    return { ok: true, role };
  }

  function resolveTemplateText(tpl, doc) {
    if (!tpl) return '';
    return String(tpl)
      .replace(/\{\{ref\}\}/g, doc.ref || 'بدون مرجع')
      .replace(/\{\{title\}\}/g, doc.title || '');
  }

  function prepareRoleView(doc, roleId = 'ORIGINAL', meta = {}, options = {}) {
    const status = meta?.status || 'DRAFT';
    const check = canExportRole(status, roleId, options.mode || 'draft');
    if (!check.ok) die(check.reason);
    const role = check.role;

    let working = C.clone(doc);

    // 1. Evaluate conditional clauses (meta.sectionRules + clause conditionExpr)
    if (G && typeof G.applyRules === 'function') {
      const fieldIds = new Set((working.fields || []).map((f) => f.id));
      const rules = { ...(meta?.sectionRules || {}) };
      for (const s of working.sections || []) {
        if (!rules[s.id] && s.clauseCode) {
          const cl = getClause(s.clauseCode);
          if (cl?.conditionExpr && fieldIds.has(cl.conditionExpr.fieldId)) {
            rules[s.id] = cl.conditionExpr;
          }
        }
      }
      if (Object.keys(rules).length) {
        const applied = G.applyRules(working, rules);
        working = applied.doc;
      }
    }

    // 2. Determine omitted clauses & redacted fields
    const omitIds = new Set(role.omitClauseIds || []);
    const omitCodes = new Set(role.omitClauseCodes || []);
    const omittedClauses = [];
    working.sections = (working.sections || []).filter((s) => {
      const drop = omitIds.has(s.id) || (s.clauseCode && omitCodes.has(s.clauseCode));
      if (drop) omittedClauses.push(s.clauseCode || s.id);
      return !drop;
    });

    if (!working.sections.length) {
      working.sections.push({
        id: 'summary',
        title: 'ملخص الوثيقة',
        text: `ملخص إجرائي للوثيقة «${working.title}» وفق دور «${role.title}».`,
        align: 'right',
      });
    }

    const redactKeys = new Set(role.redactFields || []);
    const redactKinds = new Set(role.redactKinds || []);
    for (const v of state.variables) {
      if (v.roleOverrides && v.roleOverrides[role.roleId]?.redact) {
        redactKeys.add(v.key);
      }
    }

    const placeholder = role.redactedPlaceholder || '«حقول محجوبة»';
    const redactedFields = [];
    for (const f of working.fields || []) {
      if (redactKeys.has(f.id) || redactKinds.has(f.kind)) {
        redactedFields.push(f.id);
        f.kind = 'text';
        f.required = false;
        f.value = placeholder;
      }
    }

    // Normalize {{key|filter}} tokens if any custom template used filter syntax
    for (const s of working.sections) {
      s.text = s.text.replace(/\{\{([A-Za-z][A-Za-z0-9_.-]{0,79})\|[^}]+\}\}/g, '{{$1}}');
    }

    // 3. Append role attestation & signatures block before C.snap()
    if (options.includeAttestation !== false) {
      const sigLines = [];
      if (role.attestation) sigLines.push(role.attestation);
      if (Array.isArray(role.signatures) && role.signatures.length) {
        sigLines.push(
          ...role.signatures.map((sig, i) => `**توقيع ${i + 1}:** ${sig.label}`),
        );
      }
      if (sigLines.length && !working.sections.some((s) => s.id === 'role_attestation')) {
        working.sections.push({
          id: 'role_attestation',
          title: 'الاعتماد والتوقيعات',
          text: sigLines.join('\n'),
          align: 'right',
        });
      }
    }

    // 4. Merge masterStyle inheritance: referenceDoc.docStyle <- doc.docStyle <- role.masterStyle
    const refStyle = options.referenceDoc?.docStyle || {};
    const docStyle = working.docStyle || {};
    const roleStyle = role.masterStyle || {};
    const masterStyle = {
      fontFamily: docStyle.fontFamily || refStyle.fontFamily || roleStyle.fontFamily || 'Arial',
      mar: docStyle.mar || refStyle.mar || roleStyle.mar || { top: 1134, right: 1191, bottom: 1247, left: 1191 },
      headerText:
        docStyle.headerText ||
        refStyle.headerText ||
        resolveTemplateText(role.headerTemplate, working),
      footerText:
        docStyle.footerText ||
        refStyle.footerText ||
        resolveTemplateText(role.footerTemplate, working),
    };

    return {
      doc: C.cleanProject(working),
      role,
      banner: role.banner || '',
      legacyCopyRole: role.legacyCopyRole || 'standard',
      masterStyle,
      omittedClauses,
      redactedFields,
    };
  }

  function snapshotRoleView(record, roleId = 'ORIGINAL', layoutVersion = 'matn-a4-v1', options = {}) {
    if (!record || !record.doc || !Number.isInteger(record.rev)) die('يلزم سجل مراجعة مثبت قبل تجهيز دور الوثيقة');
    const prepared = prepareRoleView(record.doc, roleId, record.meta || {}, options);
    const pin = C.snap(
      { ...record, doc: prepared.doc },
      record.rev,
      layoutVersion,
      { banner: prepared.banner, documentRole: roleId, masterStyle: prepared.masterStyle },
    );
    return {
      pin,
      masterStyle: prepared.masterStyle,
      banner: prepared.banner,
      redactedFields: prepared.redactedFields,
      omittedClauses: prepared.omittedClauses,
    };
  }

  /* ── W6: Portable Signed Template Package (matn.template/1) ── */
  function exportPortableTemplate(tpl) {
    if (!tpl || !tpl.doc) die('لا يمكن تصدير قالب فارغ');
    const coreDoc = C.cleanProject(tpl.doc);
    const payload = {
      format: 'matn.template/1',
      version: 1,
      id: tpl.id || C.id(),
      familyId: tpl.familyId || tpl.id || coreDoc.contractTypeId || 'custom',
      templateVersion: Number(tpl.version) || 1,
      name: C.label(tpl.name || coreDoc.title),
      contractTypeId: tpl.contractTypeId || coreDoc.contractTypeId || null,
      role: tpl.role || 'REFERENCE_COPY',
      masterStyle: tpl.masterStyle || coreDoc.docStyle || null,
      document: C.freshTemplate(coreDoc),
    };
    const sha256 = C.sha256(C.canonical(payload));
    return { ...payload, sha256 };
  }

  function importPortableTemplate(rawInput, existingTemplates = []) {
    const pkg = typeof rawInput === 'string' ? JSON.parse(rawInput) : C.clone(rawInput);
    if (!pkg || pkg.format !== 'matn.template/1' || pkg.version !== 1) {
      die('صيغة القالب غير مدعومة؛ يلزم matn.template/1');
    }
    if (typeof pkg.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(pkg.sha256)) {
      die('بصمة SHA-256 مفقودة أو غير صالحة في حزمة القالب');
    }
    const { sha256: claimedSha, ...payload } = pkg;
    const computedSha = C.sha256(C.canonical(payload));
    if (computedSha !== claimedSha) {
      die('فشل التحقق من سلامة حزمة القالب (تعديل غير مصرح أو تلف في البيانات)');
    }
    const cleanDoc = C.cleanProject(pkg.document);
    if (C.listSlots(cleanDoc).some((t) => !cleanDoc.fields.some((f) => f.id === t.key))) {
      die('القالب المستورد يحتوي إشارة إلى متغيّر غير معرّف');
    }
    const list = Array.isArray(existingTemplates) ? existingTemplates : [];
    const targetFamily = pkg.familyId || pkg.id;
    const targetVer = Number(pkg.templateVersion) || 1;
    if (list.some((t) => t.id === pkg.id)) {
      die('تم رفض الاستيراد: معرّف القالب مكرر (' + pkg.id + ')');
    }
    if (
      list.some(
        (t) =>
          (t.familyId || t.id) === targetFamily &&
          (Number(t.version) || 1) === targetVer,
      )
    ) {
      die(`تم رفض الاستيراد: نفس العائلة والإصدار (${targetFamily} v${targetVer}) موجود مسبقًا`);
    }
    return {
      id: pkg.id,
      name: C.label(pkg.name || cleanDoc.title),
      doc: cleanDoc,
      contractTypeId: pkg.contractTypeId || cleanDoc.contractTypeId || null,
      familyId: targetFamily,
      version: targetVer,
      role: pkg.role || 'REFERENCE_COPY',
      masterStyle: pkg.masterStyle || cleanDoc.docStyle || null,
      frozenSha256: computedSha,
    };
  }

  return {
    listContractTypes,
    getContractType,
    listClauses,
    getClause,
    effectiveVariables,
    registerContractTypeJson,
    buildDraftFromType,
    templateCompatibilityReport,
    upgradeDraftFromTemplate,
    listDocumentRoles,
    getDocumentRole,
    canExportRole,
    prepareRoleView,
    snapshotRoleView,
    exportPortableTemplate,
    importPortableTemplate,
  };
});
