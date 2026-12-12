/* Matn — Arabic legal grammar helpers, conditional clauses, and live cross-references.
   Deterministic rules only; no network, DOM, or probabilistic guessing. */
(function (root, factory) {
  const deps =
    typeof module === 'object' && module.exports ? require('./core.js') : root.MatnCore;
  const api = factory(deps);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnGrammar = api;
})(globalThis, function (C) {
  'use strict';

  const ROLE_FORMS = {
    seller: {
      m: { sg: 'بائع', duNom: 'بائعان', duAcc: 'بائعين', plNom: 'بائعون', plAcc: 'بائعين' },
      f: { sg: 'بائعة', duNom: 'بائعتان', duAcc: 'بائعتين', plNom: 'بائعات', plAcc: 'بائعات' },
    },
    buyer: {
      m: { sg: 'مشترٍ', defSg: 'مشتري', duNom: 'مشتريان', duAcc: 'مشتريين', plNom: 'مشترون', plAcc: 'مشترين' },
      f: { sg: 'مشترية', duNom: 'مشتريتان', duAcc: 'مشتريتين', plNom: 'مشتريات', plAcc: 'مشتريات' },
    },
    owner: {
      m: { sg: 'مؤجر', duNom: 'مؤجران', duAcc: 'مؤجرين', plNom: 'مؤجرون', plAcc: 'مؤجرين' },
      f: { sg: 'مؤجرة', duNom: 'مؤجرتان', duAcc: 'مؤجرتين', plNom: 'مؤجرات', plAcc: 'مؤجرات' },
    },
    tenant: {
      m: { sg: 'مستأجر', duNom: 'مستأجران', duAcc: 'مستأجرين', plNom: 'مستأجرون', plAcc: 'مستأجرين' },
      f: { sg: 'مستأجرة', duNom: 'مستأجرتان', duAcc: 'مستأجرتين', plNom: 'مستأجرات', plAcc: 'مستأجرات' },
    },
    debtor: {
      m: { sg: 'مدين', duNom: 'مدينان', duAcc: 'مدينين', plNom: 'مدينون', plAcc: 'مدينين' },
      f: { sg: 'مدينة', duNom: 'مدينتان', duAcc: 'مدينتين', plNom: 'مدينات', plAcc: 'مدينات' },
    },
    lender: {
      m: { sg: 'دائن', duNom: 'دائنان', duAcc: 'دائنين', plNom: 'دائنون', plAcc: 'دائنين' },
      f: { sg: 'دائنة', duNom: 'دائنتان', duAcc: 'دائنتين', plNom: 'دائنات', plAcc: 'دائنات' },
    },
    guarantor: {
      m: { sg: 'كفيل', duNom: 'كفيلان', duAcc: 'كفيلين', plNom: 'كفلاء', plAcc: 'كفلاء' },
      f: { sg: 'كفيلة', duNom: 'كفيلتان', duAcc: 'كفيلتين', plNom: 'كفيلات', plAcc: 'كفيلات' },
    },
    party: {
      m: { sg: 'طرف', duNom: 'طرفان', duAcc: 'طرفين', plNom: 'أطراف', plAcc: 'أطراف' },
      f: { sg: 'طرف', duNom: 'طرفان', duAcc: 'طرفين', plNom: 'أطراف', plAcc: 'أطراف' },
    },
    agent: {
      m: { sg: 'وكيل', duNom: 'وكيلان', duAcc: 'وكيلين', plNom: 'وكلاء', plAcc: 'وكلاء' },
      f: { sg: 'وكيلة', duNom: 'وكيلتان', duAcc: 'وكيلتين', plNom: 'وكيلات', plAcc: 'وكيلات' },
    },
    present: {
      m: { sg: 'حاضر', duNom: 'حاضران', duAcc: 'حاضرين', plNom: 'حاضرون', plAcc: 'حاضرين' },
      f: { sg: 'حاضرة', duNom: 'حاضرتان', duAcc: 'حاضرتين', plNom: 'حاضرات', plAcc: 'حاضرات' },
    },
  };

  function inflect(roleKey, opts = {}) {
    const entry = ROLE_FORMS[roleKey];
    if (!entry) return '';
    const gender = opts.gender === 'f' ? 'f' : 'm';
    const count = opts.count || 'singular';
    const gramCase = opts.grammaticalCase === 'acc' ? 'acc' : 'nom';
    const def = !!opts.definite;
    const g = entry[gender];
    let form;
    if (count === 'dual') form = gramCase === 'acc' ? g.duAcc : g.duNom;
    else if (count === 'plural') form = gramCase === 'acc' ? g.plAcc : g.plNom;
    else form = def && g.defSg ? g.defSg : g.sg;
    return def ? 'ال' + form : form;
  }

  function agreePhrase(roleKey, opts = {}) {
    const noun = inflect(roleKey, opts);
    if (!noun) return '';
    const gender = opts.gender === 'f' ? 'f' : 'm';
    const count = opts.count || 'singular';
    const gramCase = opts.grammaticalCase === 'acc' ? 'acc' : 'nom';
    const adjForms = {
      m: { sg: 'المذكور', duNom: 'المذكوران', duAcc: 'المذكورين', plNom: 'المذكورون', plAcc: 'المذكورين' },
      f: { sg: 'المذكورة', duNom: 'المذكورتان', duAcc: 'المذكورتين', plNom: 'المذكورات', plAcc: 'المذكورات' },
    };
    const pronForms = {
      m: { sg: 'إليه', du: 'إليهما', pl: 'إليهم' },
      f: { sg: 'إليها', du: 'إليهما', pl: 'إليهن' },
    };
    const ag = adjForms[gender];
    const adj =
      count === 'dual'
        ? gramCase === 'acc'
          ? ag.duAcc
          : ag.duNom
        : count === 'plural'
          ? gramCase === 'acc'
            ? ag.plAcc
            : ag.plNom
          : ag.sg;
    const pg = pronForms[gender];
    const pron = count === 'dual' ? pg.du : count === 'plural' ? pg.pl : pg.sg;
    return `${noun} ${adj} المشار ${pron}`;
  }

  function countPhrase(rawCount, forms = {}) {
    const n = Number(rawCount);
    if (!Number.isInteger(n) || n < 0) return String(rawCount ?? '');
    const sg = forms.sg || 'بند';
    const du = forms.du || sg + 'ان';
    const pl = forms.pl || sg + 'ات';
    const acc = forms.acc || sg + 'ًا';
    const oneAdj = forms.gender === 'f' ? 'واحدة' : 'واحد';
    if (n === 1) return `${sg} ${oneAdj}`;
    if (n === 2) return du;
    const mod100 = n % 100;
    if (mod100 >= 3 && mod100 <= 10) return `${n} ${pl}`;
    if (mod100 >= 11 && mod100 <= 99) return `${n} ${acc}`;
    return `${n} ${sg}`;
  }

  function compareNumeric(a, b) {
    const clean = (x) => C.norm(x).replace(/[٠-٩]/g, (n) => n.charCodeAt(0) - 1632).replace(/[۰-۹]/g, (n) => n.charCodeAt(0) - 1776).replace(/[٫,]/g, '.');
    const na = Number(clean(a));
    const nb = Number(clean(b));
    if (!Number.isFinite(na) || !Number.isFinite(nb)) return null;
    return na - nb;
  }

  function evalCondition(cond, doc) {
    if (!cond || !cond.fieldId) return true;
    const f = (doc?.fields || []).find((x) => x.id === cond.fieldId);
    if (!f) return false;
    const check = C.valueCheck(f);
    const val = check.empty ? '' : check.value;
    const target = C.norm(cond.value ?? '');
    switch (cond.op || 'filled') {
      case 'filled':
        return !check.empty && !check.error;
      case 'empty':
        return check.empty;
      case 'eq':
        return val === target;
      case 'neq':
        return val !== target;
      case 'gt': {
        const d = compareNumeric(val, target);
        return d !== null && d > 0;
      }
      case 'lt': {
        const d = compareNumeric(val, target);
        return d !== null && d < 0;
      }
      default:
        return true;
    }
  }

  const CLAUSE_REF = /\{\{ref\.([A-Za-z][A-Za-z0-9_.-]{0,79})\}\}/g;

  function applyRules(doc, rulesBySection = {}) {
    const hiddenIds = new Set();
    const visibleSections = [];
    const errors = [];
    const fieldIds = new Set((doc.fields || []).map((f) => f.id));
    for (const [idx, s] of (doc.sections || []).entries()) {
      const cond = rulesBySection[s.id];
      if (cond && cond.fieldId && !fieldIds.has(cond.fieldId)) {
        errors.push({
          sid: s.id,
          message: `شرط ظهور «${s.title || C.prefix(idx)}» يشير إلى حقل محذوف (${cond.fieldId})`,
        });
        visibleSections.push(C.clone(s));
        continue;
      }
      if (evalCondition(cond, doc)) visibleSections.push(C.clone(s));
      else hiddenIds.add(s.id);
    }
    const visibleIndex = new Map(visibleSections.map((s, idx) => [s.id, idx]));
    const allIds = new Set((doc.sections || []).map((s) => s.id));
    const resolvedSections = visibleSections.map((s, idx) => {
      const text = s.text.replace(CLAUSE_REF, (_, targetId) => {
        if (!allIds.has(targetId)) {
          errors.push({ sid: s.id, message: `إحالة في «${s.title || C.prefix(idx)}» إلى بند غير موجود` });
          return `[إحالة مفقودة: ${targetId}]`;
        }
        if (hiddenIds.has(targetId)) {
          errors.push({ sid: s.id, message: `إحالة في «${s.title || C.prefix(idx)}» تشير إلى بند مخفي بالشرط` });
          return `[بند مخفي: ${targetId}]`;
        }
        return C.prefix(visibleIndex.get(targetId));
      });
      return { ...s, text };
    });
    return {
      doc: { ...C.clone(doc), sections: resolvedSections },
      visibleSections: resolvedSections,
      hiddenIds: [...hiddenIds],
      errors,
    };
  }

  return {
    ROLE_FORMS,
    inflect,
    agreePhrase,
    countPhrase,
    evalCondition,
    applyRules,
  };
});
