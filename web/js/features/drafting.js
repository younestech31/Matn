(function (g) {
  'use strict';

  const { esc, toast, openModal } = g.UI;
  const ic = g.ic;
  const CE = g.CE;
  const mods = g.MatnFeatureModules || (g.MatnFeatureModules = {});

  mods.openClauseModal = function openClauseModal(ctx, pos, clause) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
    const isNew = pos == null;
    const d = getState().depotDetail;
    const title = isNew ? 'إضافة بند جديد' : `تحرير البند ${pos + 1}`;
    openModal({
      title,
      icon: isNew ? 'plus' : 'pen',
      wide: true,
      bodyHtml: `
        <form id="clauseForm">
          <label class="formlabel">عنوان البند *<input name="title" required value="${esc(clause ? clause.title : '')}" placeholder="مثال: الثمن وطريقة الدفع" /></label>
          <label class="formlabel">متن البند (استخدم <code>[اسم المتغير]</code> و<code>**نص عريض**</code>)
            <textarea name="body" rows="8" placeholder="حدد [المبلغ الإجمالي] المستحق من [المشتري] إلى [البائع].">${esc(clause ? clause.body : '')}</textarea>
          </label>
        </form>
      `,
      footHtml: `
        <button class="btn primary" type="submit" form="clauseForm">${isNew ? 'إضافة البند' : 'حفظ البند'}</button>
        ${!isNew ? `<button class="btn outline" type="button" id="clInsertVar">إدراج [متغير]</button>` : ''}
        <button class="btn outline" type="button" data-close-dlg>إلغاء</button>
      `,
      onMount(content, { setError, close }) {
        const ins = content.querySelector('#clInsertVar');
        const bodyEl = content.querySelector('textarea[name="body"]');
        if (ins && bodyEl) {
          ins.onclick = () => {
            const s = bodyEl.selectionStart || bodyEl.value.length;
            const tok = '[اسم المتغير]';
            bodyEl.value = bodyEl.value.slice(0, s) + tok + bodyEl.value.slice(bodyEl.selectionEnd || s);
            bodyEl.focus();
            bodyEl.setSelectionRange(s + 1, s + tok.length - 1);
          };
        }
        content.querySelector('#clauseForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            if (isNew) {
              await CE.call('clause_add', {
                depot_id: getState().depotId,
                title: String(fd.get('title') || ''),
                body: String(fd.get('body') || ''),
                after_pos: d.clauses && d.clauses.length ? getState().activeClausePos : null,
              });
              toast('تمت إضافة البند الجديد');
            } else {
              await CE.call('clause_update', {
                depot_id: getState().depotId,
                pos,
                title: String(fd.get('title') || ''),
                body: String(fd.get('body') || ''),
              });
              toast('تم تحديث البند');
            }
            getState().dirtyMd = false;
            close();
            await refresh();
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  };

  mods.openClauseRuleModal = function openClauseRuleModal(ctx, pos, clause) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
    const detail = getState().depotDetail;
    const current = (detail.clause_rules && detail.clause_rules[String(pos)]) || {};
    const vars = detail.variables || [];
    openModal({
      title: `شرط إظهار البند ${pos + 1}: ${clause.title}`,
      icon: 'settings',
      bodyHtml: `
        <p class="explain">يتحكم الشرط في تضمين أو إخفاء هذا البند تلقائيًا قبل حقن العقد في Word، ويُحفظ مع المسوّدة.</p>
        <form id="ruleForm">
          <label class="formlabel">المتغير المرجعي
            <select name="var">
              <option value="">— دائم الظهور (بلا شرط) —</option>
              ${vars.map((v) => `<option value="${esc(v.name)}" ${current.var === v.name ? 'selected' : ''}>${esc(v.name)}</option>`).join('')}
            </select>
          </label>
          <div class="ce-form-grid">
            <label class="formlabel">الشرط
              <select name="op">
                ${[
                  ['nonempty', 'غير فارغ'],
                  ['empty', 'فارغ'],
                  ['eq', 'يساوي'],
                  ['neq', 'لا يساوي'],
                  ['gt', 'أكبر من'],
                  ['gte', 'أكبر أو يساوي'],
                  ['lt', 'أصغر من'],
                  ['lte', 'أصغر أو يساوي'],
                ].map(([k, lbl]) => `<option value="${k}" ${current.op === k ? 'selected' : ''}>${lbl}</option>`).join('')}
              </select>
            </label>
            <label class="formlabel">القيمة المقارنة<input name="value" value="${esc(current.value || '')}" placeholder="اختياري" /></label>
          </div>
        </form>
      `,
      footHtml: `<button class="btn primary" type="submit" form="ruleForm">حفظ الشرط</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
      onMount(content, { setError, close }) {
        content.querySelector('#ruleForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            await CE.call('clause_set_rule', {
              depot_id: getState().depotId,
              pos,
              var: String(fd.get('var') || ''),
              op: String(fd.get('op') || 'nonempty'),
              value: String(fd.get('value') || ''),
            });
            toast('تم تحديث قاعدة إظهار البند');
            close();
            await refresh();
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  };

  mods.openVarPropertiesModal = async function openVarPropertiesModal(ctx, varObj) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
    const occ = await CE.call('var_occurrences', { depot_id: getState().depotId, name: varObj.name });
    const types = getState().meta.variable_types || [];
    const frozen = !!(getState().depotDetail.draft && getState().depotDetail.draft.frozen);
    openModal({
      title: `خصائص المتغير: ${varObj.name}`,
      icon: 'field',
      wide: true,
      bodyHtml: `
        <form id="varPropForm">
          <div class="ce-form-grid">
            <label class="formlabel">اسم المتغير (يُعاد تسميته في كامل العقد)
              <input name="new_name" value="${esc(varObj.name)}" ${frozen ? 'disabled' : ''} required />
            </label>
            <label class="formlabel">النوع الدلالي
              <select name="vtype" ${frozen ? 'disabled' : ''}>
                ${types.map((t) => `<option value="${esc(t.key)}" ${varObj.vtype === t.key ? 'selected' : ''}>${esc(t.label)}</option>`).join('')}
              </select>
            </label>
          </div>
          <label class="formlabel">القيمة الحالية
            <input name="value" value="${esc(varObj.value || '')}" ${frozen ? 'disabled' : ''} />
          </label>
        </form>
        <hr />
        <div class="sub">مواضع الظهور (${occ.items.length})</div>
        <div class="stack">
          ${occ.items.length
            ? occ.items.map((it) => `
                <button class="rowitem" type="button" data-jump-clause="${it.clause_pos}">
                  <div class="itemText"><b>البند ${it.clause_pos + 1}: ${esc(it.clause_title)}</b><small>…${esc(it.snippet)}…</small></div>
                  ${ic('next', 16)}
                </button>
              `).join('')
            : `<div class="muted" style="padding:12px;">لا توجد مواضع استخدام.</div>`}
        </div>
      `,
      footHtml: `
        ${!frozen ? `<button class="btn primary" type="submit" form="varPropForm">حفظ</button>
        <button class="btn outline redText" type="button" id="varDeleteBtn">حذف من النص</button>` : ''}
        <button class="btn outline" type="button" data-close-dlg>إغلاق</button>
      `,
      onMount(content, { setError, close }) {
        content.querySelectorAll('[data-jump-clause]').forEach((btn) => {
          btn.onclick = () => {
            getState().activeClausePos = Number(btn.dataset.jumpClause);
            getState().editorMode = 'paper';
            close();
            refresh().then(() => {
              const el = document.getElementById(`clause-${getState().activeClausePos}`);
              if (el) el.scrollIntoView({ block: 'start', behavior: 'smooth' });
            });
          };
        });
        const form = content.querySelector('#varPropForm');
        if (form && !frozen) {
          form.onsubmit = async (ev) => {
            ev.preventDefault();
            const fd = new FormData(ev.currentTarget);
            const newName = String(fd.get('new_name') || '').trim();
            const newType = String(fd.get('vtype') || 'text');
            const newVal = String(fd.get('value') || '');
            try {
              if (newName !== varObj.name) {
                await CE.call('var_rename', { depot_id: getState().depotId, old_name: varObj.name, new_name: newName });
              }
              await CE.call('set_variable', { depot_id: getState().depotId, name: newName, value: newVal, vtype: newType });
              getState().dirtyMd = false;
              toast('تم تحديث المتغير بنجاح');
              close();
              await refresh();
            } catch (err) {
              setError(err.message);
            }
          };
        }
        const del = content.querySelector('#varDeleteBtn');
        if (del) {
          del.onclick = async () => {
            try {
              await CE.call('var_remove', { depot_id: getState().depotId, name: varObj.name, replace_with: '' });
              getState().dirtyMd = false;
              toast('تمت إزالة المتغير من النص');
              close();
              await refresh();
            } catch (err) {
              setError(err.message);
            }
          };
        }
      },
    });
  };

  mods.openSnapshotDiffModal = async function openSnapshotDiffModal(ctx, fromRev) {
    const getState = () => ctx.state;
    const diff = await CE.call('snapshot_diff', { depot_id: getState().depotId, from_rev: fromRev });
    openModal({
      title: `مقارنة الفروق: اللقطة #${fromRev} مقابل النسخة الحالية`,
      icon: 'swap',
      wide: true,
      bodyHtml: `
        <div class="ce-kpis">
          <div class="ce-kpi ok"><span>مضاف</span><strong>${diff.summary.added}</strong></div>
          <div class="ce-kpi warn"><span>معدّل</span><strong>${diff.summary.modified}</strong></div>
          <div class="ce-kpi"><span>محذوف</span><strong>${diff.summary.removed}</strong></div>
        </div>
        ${
          diff.items.length
            ? diff.items.map((it) => `
                <div class="diff-box ${esc(it.status)}">
                  <div class="diff-meta"><strong>${esc(it.title)}</strong><span>${it.status === 'added' ? 'مضاف' : it.status === 'removed' ? 'محذوف' : 'معدّل'}</span></div>
                  <div class="diff-compare">
                    <div class="diff-col"><strong>السابق</strong><div style="white-space:pre-wrap;font-size:13px;">${esc(it.before || '—')}</div></div>
                    <div class="diff-col"><strong>الحالي</strong><div style="white-space:pre-wrap;font-size:13px;">${esc(it.after || '—')}</div></div>
                  </div>
                </div>
              `).join('')
            : `<div class="notice">لا توجد فروق بين اللقطة #${fromRev} والنسخة الحالية.</div>`
        }
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
    });
  };
})(globalThis);
