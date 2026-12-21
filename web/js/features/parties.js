(function (g) {
  'use strict';

  const { esc, toast, openModal } = g.UI;
  const ic = g.ic;
  const CE = g.CE;
  const mods = g.MatnFeatureModules || (g.MatnFeatureModules = {});

  mods.openPartiesModal = async function openPartiesModal(ctx) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;

    function openPartyFormModal(existing) {
      const rep = (existing && existing.representative) || {};
      const membersText = ((existing && existing.members) || []).map((m) => [m.name, m.identifier || '', m.share || ''].join(' | ')).join('\n');
      openModal({
        title: existing ? 'تعديل سجل طرف' : 'إضافة طرف جديد',
        icon: 'users',
        wide: true,
        bodyHtml: `
          <form id="partyForm">
            <div class="ce-form-grid">
              <label class="formlabel">نوع الطرف<select name="kind" id="pfKind">
                <option value="individual" ${existing?.kind === 'individual' ? 'selected' : ''}>شخص طبيعي</option>
                <option value="group" ${existing?.kind === 'group' ? 'selected' : ''}>مجموعة / شركاء</option>
                <option value="entity" ${existing?.kind === 'entity' ? 'selected' : ''}>شخص معنوي</option>
              </select></label>
              <label class="formlabel">الاسم الكامل / التسمية *<input name="name" required value="${esc(existing?.name || '')}" /></label>
              <label class="formlabel">رقم التعريف / السجل التجاري<input name="identifier" value="${esc(existing?.identifier || '')}" dir="ltr" /></label>
              <label class="formlabel">الصفة<input name="capacity" value="${esc(existing?.capacity || '')}" placeholder="بائع / مشترٍ / مؤجر…" /></label>
            </div>
            <label class="formlabel">العنوان<input name="address" value="${esc(existing?.address || '')}" /></label>
            <label class="formlabel" id="pfMembersWrap" ${existing?.kind === 'group' ? '' : 'hidden'}>أعضاء المجموعة (سطر لكل شريك: الاسم | رقم الهوية | الحصة)
              <textarea name="members_raw" rows="3">${esc(membersText)}</textarea>
            </label>
            <hr />
            <div class="sub">الممثّل القانوني (اختياري)</div>
            <div class="ce-form-grid">
              <label class="formlabel">اسم الممثّل<input name="rep_name" value="${esc(rep.name || '')}" /></label>
              <label class="formlabel">صفة التمثيل<input name="rep_role" value="${esc(rep.role || '')}" placeholder="وكيل / مسيّر" /></label>
            </div>
            <label class="formlabel">سند التمثيل<input name="rep_basis" value="${esc(rep.basis || '')}" placeholder="مثال: وكالة موثقة رقم..." /></label>
          </form>
        `,
        footHtml: `<button class="btn primary" type="submit" form="partyForm">حفظ الطرف</button><button class="btn outline" type="button" id="pfBack">رجوع</button>`,
        onMount(content, { setError }) {
          const kindEl = content.querySelector('#pfKind');
          const mWrap = content.querySelector('#pfMembersWrap');
          kindEl.onchange = () => { mWrap.hidden = kindEl.value !== 'group'; };
          content.querySelector('#pfBack').onclick = () => mods.openPartiesModal(ctx);
          content.querySelector('#partyForm').onsubmit = async (ev) => {
            ev.preventDefault();
            const fd = new FormData(ev.currentTarget);
            const members = String(fd.get('members_raw') || '')
              .split('\n').map((l) => l.trim()).filter(Boolean)
              .map((l) => {
                const [name, identifier, share] = l.split('|').map((x) => (x || '').trim());
                return { name, identifier: identifier || '', share: share || '' };
              });
            const repName = String(fd.get('rep_name') || '').trim();
            try {
              await CE.call('party_save', {
                party_id: existing ? existing.id : null,
                payload: {
                  kind: fd.get('kind'),
                  name: fd.get('name'),
                  identifier: fd.get('identifier'),
                  capacity: fd.get('capacity'),
                  address: fd.get('address'),
                  members,
                  representative: repName ? { name: repName, role: fd.get('rep_role'), basis: fd.get('rep_basis') } : null,
                },
              });
              toast('تم حفظ سجل الطرف');
              mods.openPartiesModal(ctx);
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    function openBindPartyModal(partyId, vars) {
      openModal({
        title: 'ربط طرف بمتغير في العقد',
        icon: 'link',
        bodyHtml: `
          <form id="bindForm">
            <label class="formlabel">اختر المتغير
              <select name="var_name">${vars.map((v) => `<option value="${esc(v.name)}">${esc(v.name)}</option>`).join('')}</select>
            </label>
            <label class="formlabel">وصف الدور داخل العقد<input name="role_label" placeholder="مثال: البائع / المشتري / المؤجر" /></label>
          </form>
        `,
        footHtml: `<button class="btn primary" type="submit" form="bindForm">ربط وحفظ اللقطة</button><button class="btn outline" type="button" id="bfBack">رجوع</button>`,
        onMount(content, { setError }) {
          content.querySelector('#bfBack').onclick = () => mods.openPartiesModal(ctx);
          content.querySelector('#bindForm').onsubmit = async (ev) => {
            ev.preventDefault();
            const fd = new FormData(ev.currentTarget);
            try {
              await CE.call('party_bind', {
                depot_id: getState().depotId,
                party_id: partyId,
                var_name: fd.get('var_name'),
                role_label: fd.get('role_label'),
              });
              toast('تم ربط الطرف وحفظ لقطته المجمّدة داخل العقد');
              await refresh();
              mods.openPartiesModal(ctx);
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    const list = await CE.call('parties_list');
    const rows = list.rows || [];
    const vars = (getState().depotDetail && getState().depotDetail.variables) || [];
    const bindings = (getState().depotDetail && getState().depotDetail.party_bindings) || {};
    const hasDraft = !!(getState().depotDetail && getState().depotDetail.draft);
    const frozen = !!(hasDraft && getState().depotDetail.draft.frozen);

    openModal({
      title: 'سجل الأطراف والتمثيل واللقطات المجمّدة',
      icon: 'users',
      wide: true,
      bodyHtml: `
        <p class="explain">تُحفظ الأسماء المتشابهة بسجلات مستقلة دون دمج تلقائي. عند ربط طرف بمتغير داخل العقد تُحفظ <strong>لقطة مجمّدة</strong> داخل المسوّدة.</p>
        <div style="margin-bottom:12px;"><button class="btn primary small" type="button" id="partyAddBtn">${ic('plus', 15)}<span>إضافة طرف جديد</span></button></div>
        ${rows.length
          ? rows.map((p) => `
              <div class="party-card">
                <div class="party-head">
                  <strong>${esc(p.name)}</strong>
                  <span class="ce-tag">${esc(p.kind === 'group' ? 'مجموعة / شركاء' : p.kind === 'entity' ? 'شخص معنوي' : 'شخص طبيعي')} · v${p.version}</span>
                </div>
                <div class="muted" style="font-size:13px;">${esc(p.summary)}</div>
                <div class="inline" style="gap:6px;margin-top:8px;flex-wrap:wrap;">
                  ${hasDraft && !frozen && vars.length ? `<button class="btn ghost small" type="button" data-party-bind="${esc(p.id)}">ربط بمتغير في العقد</button>` : ''}
                  <button class="btn outline small" type="button" data-party-edit="${esc(p.id)}">تعديل</button>
                  <button class="btn outline small redText" type="button" data-party-del="${esc(p.id)}">حذف من السجل</button>
                </div>
              </div>
            `).join('')
          : `<div class="notice">لا توجد أطراف مسجلة بعد. أضف طرفًا فرديًا أو مجموعة شركاء أو شركة مع ممثّلها القانوني.</div>`}
        ${Object.keys(bindings).length ? `
          <hr />
          <div class="sub">الأطراف المرتبطة بهذه المسوّدة (لقطات مجمّدة)</div>
          ${Object.values(bindings).map((b) => `
            <div class="ce-doc-row">
              <div><strong>[${esc(b.var_name)}]</strong> — ${esc(b.display_value)}<div class="muted">دور: ${esc(b.role_label)} · لقطة v${b.party_version}</div></div>
              ${!frozen ? `<button class="btn outline small redText" type="button" data-party-unbind="${esc(b.var_name)}">فصل</button>` : ''}
            </div>
          `).join('')}
        ` : ''}
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      onMount(content, { setError }) {
        content.querySelector('#partyAddBtn').onclick = () => openPartyFormModal(null);
        content.querySelectorAll('[data-party-edit]').forEach((b) => {
          b.onclick = () => openPartyFormModal(rows.find((r) => r.id === b.dataset.partyEdit));
        });
        content.querySelectorAll('[data-party-del]').forEach((b) => {
          b.onclick = async () => {
            try {
              await CE.call('party_delete', { party_id: b.dataset.partyDel });
              toast('حُذف الطرف من السجل (اللقطات المرتبطة بعقود سابقة محفوظة)');
              mods.openPartiesModal(ctx);
            } catch (err) {
              setError(err.message);
            }
          };
        });
        content.querySelectorAll('[data-party-bind]').forEach((b) => {
          b.onclick = () => openBindPartyModal(b.dataset.partyBind, vars);
        });
        content.querySelectorAll('[data-party-unbind]').forEach((b) => {
          b.onclick = async () => {
            try {
              await CE.call('party_unbind', { depot_id: getState().depotId, var_name: b.dataset.partyUnbind });
              toast('تم فصل الربط');
              await refresh();
              mods.openPartiesModal(ctx);
            } catch (err) {
              setError(err.message);
            }
          };
        });
      },
    });
  };
})(globalThis);
