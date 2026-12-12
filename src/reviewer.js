/* Matn — M25 offline deterministic linguistic & agreement reviewer.
   Zero network calls, zero auto-application; explicit confirmation required for sensitive clauses. */
(function (root, factory) {
  const deps =
    typeof module === 'object' && module.exports
      ? { C: require('./core.js'), G: require('./grammar.js') }
      : { C: root.MatnCore, G: root.MatnGrammar };
  const api = factory(deps.C, deps.G);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnReviewer = api;
})(globalThis, function (C, G) {
  'use strict';

  const SENSITIVE_KINDS = new Set(['person', 'money', 'date', 'area', 'duration', 'code']);
  const TOKEN_OR_BOLD = /(\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}|\*\*)/g;
  const ROLE_SINGULAR_PATTERNS = [
    { fieldKey: 'seller', roleKey: 'seller', re: /(^|\s)(البائع)(?=\s|$|[،.؛])/gu },
    { fieldKey: 'buyer', roleKey: 'buyer', re: /(^|\s)(المشتري)(?=\s|$|[،.؛])/gu },
    { fieldKey: 'owner', roleKey: 'owner', re: /(^|\s)(المؤجر)(?=\s|$|[،.؛])/gu },
    { fieldKey: 'tenant', roleKey: 'tenant', re: /(^|\s)(المستأجر)(?=\s|$|[،.؛])/gu },
    { fieldKey: 'debtor', roleKey: 'debtor', re: /(^|\s)(المدين)(?=\s|$|[،.؛])/gu },
    { fieldKey: 'lender', roleKey: 'lender', re: /(^|\s)(الدائن)(?=\s|$|[،.؛])/gu },
  ];

  function mapTextRuns(sectionText, transformFn) {
    return String(sectionText || '')
      .split(TOKEN_OR_BOLD)
      .map((part) => {
        if (!part || part === '**' || /^\{\{[A-Za-z][A-Za-z0-9_.-]{0,79}\}\}$/.test(part)) {
          return part;
        }
        return transformFn(part);
      })
      .join('');
  }

  function cleanSpacingAndPunctuation(text) {
    return mapTextRuns(text, (segment) =>
      segment
        .split('\n')
        .map((line) =>
          line
            .replace(/ {2,}/g, ' ')
            .replace(/ +([،؛.؟!:])/g, '$1')
            .replace(/([،؛])(?=[\u0600-\u06FF\p{L}])/gu, '$1 '),
        )
        .join('\n'),
    );
  }

  function removeDuplicateAdjacentWords(text) {
    const re = /(^|[\s،؛])(في|من|على|إلى|عن|أن|أو|مع)\s+\2(?=$|[\s،؛.])/gu;
    return mapTextRuns(text, (segment) => segment.replace(re, '$1$2'));
  }

  function sectionSensitiveFields(doc, section) {
    const dict = new Map((doc.fields || []).map((f) => [f.id, f]));
    const keys = new Set(C.slots(section.text).map((s) => s.key));
    const list = [];
    for (const k of keys) {
      const f = dict.get(k);
      if (f && SENSITIVE_KINDS.has(f.kind)) list.push(f);
    }
    return list;
  }

  function analyze(doc, meta = {}) {
    const cleanDoc = C.cleanProject(doc);
    const partyRoles = meta?.partyRoles || {};
    const suggestions = [];

    cleanDoc.sections.forEach((sec, idx) => {
      const secTitle = sec.title || C.prefix(idx);
      const sensFields = sectionSensitiveFields(cleanDoc, sec);
      const sensitive = sensFields.length > 0;
      const sensitiveLabels = sensFields.map((f) => f.label);

      const punctFixed = cleanSpacingAndPunctuation(sec.text);
      if (punctFixed !== sec.text) {
        suggestions.push({
          id: `${sec.id}:punctuation`,
          sid: sec.id,
          sectionTitle: secTitle,
          kind: 'punctuation',
          severity: 'suggest',
          title: 'ضبط المسافات وعلامات الترقيم العربية',
          reason: 'إزالة الفراغات المكررة أو السابقة لعلامات الترقيم مع إبقاء حقول الربط ثابتة.',
          before: sec.text,
          after: punctFixed,
          sensitive,
          sensitiveLabels,
        });
      }

      const dedupFixed = removeDuplicateAdjacentWords(sec.text);
      if (dedupFixed !== sec.text) {
        suggestions.push({
          id: `${sec.id}:repetition`,
          sid: sec.id,
          sectionTitle: secTitle,
          kind: 'repetition',
          severity: 'warn',
          title: 'تكرار متجاور لحرف جر أو أداة ربط',
          reason: 'رُصدت كلمة مكررة مباشرة في النص ويمكن حذف التكرار المقترح.',
          before: sec.text,
          after: dedupFixed,
          sensitive,
          sensitiveLabels,
        });
      }

      for (const rule of ROLE_SINGULAR_PATTERNS) {
        const rb = partyRoles[rule.fieldKey];
        if (!rb || rb.kind !== 'group') continue;
        const memberCount = Array.isArray(rb.snapshot?.members) ? rb.snapshot.members.length : 0;
        const countTag = memberCount === 2 ? 'dual' : 'plural';
        const pluralWord = G.inflect(rule.roleKey, { count: countTag, definite: true });
        if (!pluralWord) continue;
        const match = rule.re.exec(sec.text);
        if (!match) continue;
        const nextText = mapTextRuns(sec.text, (seg) =>
          seg.replace(rule.re, (_, lead) => lead + pluralWord),
        );
        if (nextText !== sec.text) {
          suggestions.push({
            id: `${sec.id}:agreement:${rule.fieldKey}`,
            sid: sec.id,
            sectionTitle: secTitle,
            kind: 'agreement',
            severity: 'warn',
            title: `عدم مطابقة الصفة لتعدّد الطرف («${match[2]}» ← «${pluralWord}»)`,
            reason: `الطرف المربوط في لقطة السجل هو حالة تعدّد (${memberCount || 'متعدد'})؛ يُقترح ضبط الصياغة إلى «${pluralWord}» مع تأكيد صريح.`,
            before: sec.text,
            after: nextText,
            sensitive: true,
            sensitiveLabels: sensitiveLabels.length ? sensitiveLabels : [rule.fieldKey],
          });
        }
      }

      if (sec.text.length > 900 && !sec.text.includes('\n')) {
        suggestions.push({
          id: `${sec.id}:readability`,
          sid: sec.id,
          sectionTitle: secTitle,
          kind: 'readability',
          severity: 'suggest',
          title: 'بند طويل في فقرة واحدة',
          reason: `يتجاوز نص البند 900 محرف دون فاصل أسطر (${sec.text.length})؛ قد يسهّل تقسيمه المراجعة البصرية.`,
          before: sec.text.slice(0, 140) + '…',
          after: null,
          sensitive: false,
          sensitiveLabels: [],
        });
      }
    });

    return {
      analyzedAt: Date.now(),
      networkUsed: false,
      autoApplied: false,
      totalSuggestions: suggestions.length,
      suggestions,
    };
  }

  function applySuggestions(doc, suggestions, decisions = {}, sensitiveConfirmations = {}) {
    const next = C.clone(doc);
    const appliedIds = [];
    const rejectedIds = [];
    const bySection = new Map(next.sections.map((s) => [s.id, s]));

    for (const s of suggestions || []) {
      const choice = decisions[s.id] || 'reject';
      if (choice !== 'accept' || typeof s.after !== 'string') {
        rejectedIds.push(s.id);
        continue;
      }
      if (s.sensitive && sensitiveConfirmations[s.id] !== true) {
        throw new Error(
          `يلزم قرار صريح وتأكيد خاص قبل تعديل صياغة تمس بندًا بحقول حساسة (${s.sectionTitle}).`,
        );
      }
      const target = bySection.get(s.sid);
      if (!target) continue;
      const beforeSlots = C.slots(target.text).map((x) => x.key).join('|');
      const beforeRefs = C.clauseRefs(target.text).map((x) => x.targetId).join('|');
      let updated = s.after;
      if (s.kind === 'punctuation') updated = cleanSpacingAndPunctuation(target.text);
      else if (s.kind === 'repetition') updated = removeDuplicateAdjacentWords(target.text);
      else if (target.text !== s.before) {
        throw new Error(`تغيّر نص «${s.sectionTitle}» بعد التحليل؛ أعد الفحص اللغوي أولًا.`);
      }
      const afterSlots = C.slots(updated).map((x) => x.key).join('|');
      const afterRefs = C.clauseRefs(updated).map((x) => x.targetId).join('|');
      if (beforeSlots !== afterSlots || beforeRefs !== afterRefs) {
        throw new Error('رُفض الاقتراح لأنه يمس مواضع الحقول أو الإحالات المرجعية.');
      }
      target.text = updated;
      appliedIds.push(s.id);
    }

    const validated = C.cleanProject(next);
    return { doc: validated, appliedIds, rejectedIds };
  }

  return {
    SENSITIVE_KINDS,
    analyze,
    applySuggestions,
  };
});
