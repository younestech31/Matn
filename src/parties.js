/* Matn — local party & representation registry with immutable per-draft snapshots.
   Two people with identical names keep separate IDs and never auto-merge. */
(function (root, factory) {
  const deps =
    typeof module === 'object' && module.exports ? require('./core.js') : root.MatnCore;
  const api = factory(deps);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MatnParties = api;
})(globalThis, function (C) {
  'use strict';

  function cleanOneLine(v, max = 140) {
    return C.label(String(v ?? '').replace(/[\u0000-\u001f\uFFFE\uFFFF\uD800-\uDFFF]/gu, '')).slice(0, max);
  }

  function normalizeMembers(raw) {
    if (!Array.isArray(raw)) return [];
    return raw
      .map((m) => ({
        name: cleanOneLine(m?.name, 90),
        identifier: cleanOneLine(m?.identifier, 60),
        share: cleanOneLine(m?.share, 40),
      }))
      .filter((m) => m.name);
  }

  function normalizeRep(raw) {
    if (!raw || !cleanOneLine(raw.name, 90)) return null;
    return {
      name: cleanOneLine(raw.name, 90),
      role: cleanOneLine(raw.role, 60) || 'ممثّل',
      basis: cleanOneLine(raw.basis, 120),
    };
  }

  function createParty(input = {}) {
    const kind = ['individual', 'group', 'entity'].includes(input.kind) ? input.kind : 'individual';
    const name = cleanOneLine(input.name, 120);
    if (!name) throw new Error('أدخل اسم الطرف أو الجهة.');
    const members = kind === 'group' ? normalizeMembers(input.members) : [];
    if (kind === 'group' && members.length < 2) {
      throw new Error('حالة التعدّد تتطلّب تسمية شريكين على الأقل.');
    }
    return {
      id: cleanOneLine(input.id, 60) || 'p-' + C.id(),
      version: Math.max(1, Number(input.version) || 1),
      kind,
      name,
      identifier: cleanOneLine(input.identifier, 60),
      capacity: cleanOneLine(input.capacity, 60),
      address: cleanOneLine(input.address, 140),
      members,
      representative: normalizeRep(input.representative),
      updatedAt: Number(input.updatedAt) || Date.now(),
    };
  }

  function updateParty(existing, patch = {}) {
    if (!existing || !existing.id) throw new Error('سجل الطرف غير موجود');
    return createParty({
      ...C.clone(existing),
      ...patch,
      id: existing.id,
      version: (Number(existing.version) || 1) + 1,
      updatedAt: Date.now(),
    });
  }

  function formatSummary(party) {
    if (!party) return '';
    let base = party.name;
    if (party.kind === 'group' && Array.isArray(party.members) && party.members.length) {
      const list = party.members
        .map((m) => m.name + (m.identifier ? ` (${m.identifier})` : '') + (m.share ? ` [${m.share}]` : ''))
        .join('، ');
      base = `${party.name}: ${list}`;
    } else if (party.identifier) {
      base += ` (${party.identifier})`;
    }
    if (party.representative && party.representative.name) {
      const rep = party.representative;
      const basis = rep.basis ? ` بموجب ${rep.basis}` : '';
      base += ` — يمثّله ${rep.name} (${rep.role}${basis})`;
    }
    return base.slice(0, 400);
  }

  function bindRole(party, fieldId, roleLabel = '') {
    if (!party || !party.id) throw new Error('اختر طرفًا صالحًا للربط.');
    if (!fieldId) throw new Error('اختر حقلًا في المسودة.');
    return {
      fieldId,
      partyId: party.id,
      partyVersion: party.version,
      kind: party.kind,
      roleLabel: cleanOneLine(roleLabel, 70) || party.capacity || 'طرف',
      displayValue: formatSummary(party),
      snapshot: C.clone(party),
      boundAt: Date.now(),
    };
  }

  function isStaleRole(roleBinding, currentRegistryParty) {
    if (!roleBinding || !currentRegistryParty) return false;
    return Number(currentRegistryParty.version) !== Number(roleBinding.partyVersion);
  }

  function findByName(parties, name) {
    const needle = C.label(name);
    if (!needle) return [];
    return (parties || []).filter((p) => C.label(p.name) === needle);
  }

  return {
    createParty,
    updateParty,
    formatSummary,
    bindRole,
    isStaleRole,
    findByName,
  };
});
