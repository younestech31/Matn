(function (g) {
  'use strict';

  const { esc, fmtBytes, shortDate, toast, openModal, downloadBase64, fileToBase64 } = g.UI;
  const ic = g.ic;
  const CE = g.CE;

  function makeFeatures(ctx) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;

    // ------------------------------------------------------------ Clause add / edit / rule
    function openClauseModal(pos, clause) {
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
    }

    function openClauseRuleModal(pos, clause) {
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
    }

    // ------------------------------------------------------------ Variable properties / rename / delete / occurrences
    async function openVarPropertiesModal(varObj) {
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
    }

    // ------------------------------------------------------------ Snapshot diff
    async function openSnapshotDiffModal(fromRev) {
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
    }

    // ------------------------------------------------------------ Arabic Grammar & Tafqeet
    function openGrammarModal() {
      const roles = getState().meta.grammar_roles || [];
      const clauses = (getState().depotDetail && getState().depotDetail.clauses) || [];
      openModal({
        title: 'الصياغة القانونية العربية والتفقيط',
        icon: 'scales',
        wide: true,
        bodyHtml: `
          <div class="subtab">
            <button type="button" class="on" data-gtab="inflect">تصريف الصفات والإعراب</button>
            <button type="button" data-gtab="tafqeet">تحويل الأرقام والمبالغ والتواريخ</button>
          </div>
          <div id="gtabInflect">
            <div class="ce-form-grid">
              <label class="formlabel">الصفة القانونية<select id="grRole">${roles.map((r) => `<option value="${esc(r.key)}">${esc(r.label)}</option>`).join('')}</select></label>
              <label class="formlabel">النوع<select id="grGender"><option value="m">مذكر</option><option value="f">مؤنث</option></select></label>
              <label class="formlabel">العدد<select id="grCount"><option value="singular">مفرد</option><option value="dual">مثنى</option><option value="plural">جمع</option></select></label>
              <label class="formlabel">الحالة الإعرابية<select id="grCase"><option value="nom">مرفوع</option><option value="acc">منصوب / مجرور</option></select></label>
            </div>
            <label class="checkbox" style="margin-top:6px;"><input type="checkbox" id="grDef" checked /><span>معرّف بـ «ال»</span></label>
            <div class="gram-preview" id="grPreview">—</div>
            <div class="inline" style="gap:8px;flex-wrap:wrap;">
              <button class="btn outline small" type="button" id="grCopyWord">نسخ الكلمة</button>
              <button class="btn outline small" type="button" id="grCopyPhrase">نسخ العبارة الكاملة</button>
              ${clauses.length ? `<button class="btn primary small" type="button" id="grInsertClause">إدراج في البند النشط</button>` : ''}
            </div>
          </div>
          <div id="gtabTafqeet" hidden>
            <div class="ce-form-grid">
              <label class="formlabel">نوع التحويل<select id="tfKind"><option value="amount">مبلغ مالي (دج)</option><option value="number">عدد</option><option value="area">مساحة (متر مربع)</option><option value="date">تاريخ (YYYY-MM-DD أو DD/MM/YYYY)</option></select></label>
              <label class="formlabel">القيمة<input id="tfValue" placeholder="مثال: 2500000" dir="ltr" /></label>
              <label class="formlabel">الإعراب<select id="tfCase"><option value="nom">مرفوع (ثلاثون)</option><option value="gen">مجرور أو منصوب (ثلاثين)</option></select></label>
            </div>
            <div class="gram-preview" id="tfPreview">—</div>
            <div class="inline" style="gap:8px;">
              <button class="btn outline small" type="button" id="tfCopy">نسخ النتيجة</button>
              <button class="btn outline small" type="button" id="tfClear">مسح</button>
            </div>
          </div>
        `,
        footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
        onMount(content, { setError, close }) {
          let last = { word: '', phrase: '' };
          const updateGr = async () => {
            try {
              last = await CE.call('grammar_compute', {
                role_key: content.querySelector('#grRole').value,
                gender: content.querySelector('#grGender').value,
                count: content.querySelector('#grCount').value,
                grammatical_case: content.querySelector('#grCase').value,
                definite: content.querySelector('#grDef').checked,
              });
              content.querySelector('#grPreview').textContent = `${last.phrase}  (${last.word})`;
            } catch (err) {
              setError(err.message);
            }
          };
          ['#grRole', '#grGender', '#grCount', '#grCase', '#grDef'].forEach((s) => {
            content.querySelector(s).onchange = updateGr;
          });
          updateGr();

          content.querySelectorAll('[data-gtab]').forEach((b) => {
            b.onclick = () => {
              content.querySelectorAll('[data-gtab]').forEach((x) => x.classList.remove('on'));
              b.classList.add('on');
              content.querySelector('#gtabInflect').hidden = b.dataset.gtab !== 'inflect';
              content.querySelector('#gtabTafqeet').hidden = b.dataset.gtab !== 'tafqeet';
            };
          });
          content.querySelector('#grCopyWord').onclick = () => { navigator.clipboard?.writeText(last.word); toast('تم نسخ الكلمة'); };
          content.querySelector('#grCopyPhrase').onclick = () => { navigator.clipboard?.writeText(last.phrase); toast('تم نسخ العبارة'); };
          const ins = content.querySelector('#grInsertClause');
          if (ins) {
            ins.onclick = async () => {
              try {
                const pos = getState().activeClausePos || 0;
                const cl = clauses[pos];
                if (!cl) return;
                await CE.call('clause_update', {
                  depot_id: getState().depotId,
                  pos,
                  body: `${cl.body} ${last.phrase}`.trim(),
                });
                getState().dirtyMd = false;
                toast('تم إدراج الصياغة في البند');
                close();
                await refresh();
              } catch (err) {
                setError(err.message);
              }
            };
          }
          let tfTimer, tfSequence = 0;
          const updateTafqeet = () => {
            clearTimeout(tfTimer);
            const sequence = ++tfSequence;
            const value = content.querySelector('#tfValue').value.trim();
            const preview = content.querySelector('#tfPreview');
            setError('');
            if (!value) { preview.textContent = '—'; return; }
            preview.textContent = 'جارٍ التحويل…';
            tfTimer = setTimeout(async () => {
              try {
                const r = await CE.call('tafqeet', {
                  kind: content.querySelector('#tfKind').value,
                  value,
                  grammatical_case: content.querySelector('#tfCase').value,
                });
                if (sequence === tfSequence) preview.textContent = r.text;
              } catch (err) {
                if (sequence !== tfSequence) return;
                preview.textContent = '—';
                setError(err.message);
              }
            }, 250);
          };
          content.querySelector('#tfValue').addEventListener('input', updateTafqeet);
          content.querySelector('#tfKind').addEventListener('change', updateTafqeet);
          content.querySelector('#tfCase').addEventListener('change', updateTafqeet);
          content.querySelector('#tfClear').onclick = () => {
            content.querySelector('#tfValue').value = '';
            updateTafqeet();
          };
          content.querySelector('#tfCopy').onclick = () => {
            const t = content.querySelector('#tfPreview').textContent;
            if (t && t !== '—' && t !== 'جارٍ التحويل…') { navigator.clipboard?.writeText(t); toast('تم نسخ التفقيط'); }
          };
        },
      });
    }

    // ------------------------------------------------------------ Local Deterministic Linguistic Reviewer
    async function openLinguistModal() {
      const report = await CE.call('linguist_analyze', { depot_id: getState().depotId });
      const frozen = !!(getState().depotDetail.draft && getState().depotDetail.draft.frozen);
      openModal({
        title: 'المساعد اللغوي المحلي (حتمي — بدون AI)',
        icon: 'scales',
        wide: true,
        bodyHtml: report.count
          ? `
            <p class="explain">رُصدت <strong>${report.count}</strong> ملاحظة (${report.applicable_count} قابلة للتطبيق، ${report.sensitive_count} في بنود حساسة). لا يُطبَّق أي تعديل تلقائيًا.</p>
            <div id="lingList">
              ${report.suggestions.map((s) => `
                <div class="sugg-card ${s.sensitive ? 'sensitive' : ''}">
                  <div class="sugg-head">
                    <strong>${esc(s.title)}</strong>
                    <span class="ce-tag ${s.sensitive ? 'warn' : 'ok'}">البند ${s.clause_pos + 1}${s.sensitive ? ' · حساس' : ''}</span>
                  </div>
                  <div class="muted">${esc(s.reason)}</div>
                  ${s.applicable && !frozen ? `
                    <label class="checkbox" style="margin-top:8px;">
                      <input type="checkbox" data-ling-pick="${esc(s.id)}" data-ling-sens="${s.sensitive ? '1' : '0'}" />
                      <span>اختيار هذا الاقتراح للتطبيق</span>
                    </label>
                  ` : ''}
                </div>
              `).join('')}
            </div>
            ${report.sensitive_count && !frozen ? `
              <label class="sens-confirm">
                <input type="checkbox" id="lingConfirmSens" />
                <span>أؤكد مراجعتي للتعديلات المقترحة على البنود الحساسة (أسماء، مبالغ، تواريخ، مساحات).</span>
              </label>
            ` : ''}
          `
          : `<div class="notice">لا توجد ملاحظات ترقيم أو تكرار أو مطابقة في المسوّدة الحالية.</div>`,
        footHtml: `
          ${report.applicable_count && !frozen ? `<button class="btn primary" type="button" id="lingApplyBtn">تطبيق المحدد</button>` : ''}
          <button class="btn outline" type="button" data-close-dlg>إغلاق</button>
        `,
        onMount(content, { setError, close }) {
          const btn = content.querySelector('#lingApplyBtn');
          if (btn) {
            btn.onclick = async () => {
              const ids = Array.from(content.querySelectorAll('[data-ling-pick]:checked')).map((el) => el.dataset.lingPick);
              if (!ids.length) {
                setError('اختر اقتراحًا واحدًا على الأقل');
                return;
              }
              const confirmed = !!(content.querySelector('#lingConfirmSens') && content.querySelector('#lingConfirmSens').checked);
              try {
                const res = await CE.call('linguist_apply', {
                  depot_id: getState().depotId,
                  suggestion_ids: ids,
                  confirmed_sensitive: confirmed,
                });
                getState().dirtyMd = false;
                toast(`تم تطبيق ${res.applied} اقتراحات وحفظ لقطة إصدار`);
                close();
                await refresh();
              } catch (err) {
                setError(err.message);
              }
            };
          }
        },
      });
    }

    // ------------------------------------------------------------ Party registry & immutable bindings
    async function openPartiesModal() {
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
                openPartiesModal();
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
                openPartiesModal();
              } catch (err) {
                setError(err.message);
              }
            };
          });
        },
      });
    }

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
          content.querySelector('#pfBack').onclick = () => openPartiesModal();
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
              openPartiesModal();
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
          content.querySelector('#bfBack').onclick = () => openPartiesModal();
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
              openPartiesModal();
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    // ------------------------------------------------------------ DOCX Import with Diff
    function triggerDocxImport() {
      document.getElementById('ceDocxImportInput').click();
    }

    async function handleDocxImportFile(file) {
      try {
        const content_b64 = await fileToBase64(file);
        const preview = await CE.call('docx_import_preview', {
          filename: file.name,
          content_b64,
          depot_id: getState().depotId,
        });
        openModal({
          title: `استيراد Word: ${preview.filename}`,
          icon: 'upload',
          wide: true,
          bodyHtml: `
            <div class="ce-kpis">
              <div class="ce-kpi"><span>البنود المكتشفة</span><strong>${preview.clause_count}</strong></div>
              <div class="ce-kpi ok"><span>مضاف</span><strong>${preview.diff.summary.added}</strong></div>
              <div class="ce-kpi warn"><span>معدّل</span><strong>${preview.diff.summary.modified}</strong></div>
              <div class="ce-kpi"><span>محذوف</span><strong>${preview.diff.summary.removed}</strong></div>
            </div>
            ${preview.warnings.length ? `<div class="notice warm" style="margin-bottom:12px;">${preview.warnings.map((w) => `<div>• ${esc(w)}</div>`).join('')}</div>` : ''}
            <label class="formlabel">النص المحوّل (قابل للمراجعة قبل الاستيراد)
              <textarea id="docxImportMd" rows="10" class="source">${esc(preview.markdown)}</textarea>
            </label>
          `,
          footHtml: `<button class="btn primary" type="button" id="docxApplyBtn">اعتماد الاستيراد وحفظ لقطة</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { setError, close }) {
            content.querySelector('#docxApplyBtn').onclick = async () => {
              try {
                await CE.call('docx_import_apply', {
                  depot_id: getState().depotId,
                  markdown: content.querySelector('#docxImportMd').value,
                  filename: preview.filename,
                });
                getState().dirtyMd = false;
                toast('تم استيراد ملف Word وحفظ لقطة إصدار جديدة');
                close();
                await refresh();
              } catch (err) {
                setError(err.message);
              }
            };
          },
        });
      } catch (err) {
        toast(err.message, 'error');
      }
    }

    // ------------------------------------------------------------ Contract Models (act_modele, distinct from fixed .docx templates)
    async function openSaveModelModal(onSaved) {
      const detail = getState().depotDetail || {};
      const actTypes = (getState().meta && getState().meta.act_types) || [];
      const currentType = (detail.type && detail.type.label_ar) || actTypes[0] || 'عام';
      openModal({
        title: 'حفظ صياغة العقد الحالي كنموذج عقد',
        icon: 'list',
        bodyHtml: `
          <p class="explain">تُحفظ بنية البنود وصياغتها والمتغيرات فقط في قسم <strong>نماذج العقود</strong> (دون قيم الأطراف أو المبالغ الخاصة بهذا الملف، ودون أي مساس بقالب Word الرسمي الثابت).</p>
          <form id="modelSaveForm" class="stack" style="gap:10px;">
            <label class="formlabel">اسم نموذج العقد *<input name="label" required placeholder="مثال: بيع عقار سكني — صياغة المكتب المعتادة" /></label>
            <label class="formlabel">نوع العقد
              <select name="type_label">
                ${actTypes.map((t) => `<option value="${esc(t)}" ${t === currentType ? 'selected' : ''}>${esc(t)}</option>`).join('')}
              </select>
            </label>
          </form>
        `,
        footHtml: `<button class="btn primary" type="submit" form="modelSaveForm">حفظ النموذج</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
        onMount(content, { setError, close }) {
          content.querySelector('#modelSaveForm').onsubmit = async (ev) => {
            ev.preventDefault();
            try {
              const fd = new FormData(ev.currentTarget);
              const label = String(fd.get('label') || '').trim();
              const type_label = String(fd.get('type_label') || '').trim();
              const res = await CE.call('modele_save', { depot_id: getState().depotId, label, type_label });
              getState().meta.modeles = res.modeles;
              toast('تم حفظ النموذج في «نماذج العقود»');
              close();
              if (onSaved) await onSaved(res.modele);
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    async function openModelEditorModal(modele, onSaved) {
      const isEdit = !!(modele && modele.id);
      const actTypes = (getState().meta && getState().meta.act_types) || ['عام'];
      const defaultType = isEdit ? modele.type_label : actTypes[0] || 'عام';
      const defaultMd = isEdit
        ? modele.markdown || ''
        : '# تمهيد\nحُرر هذا العقد بين [الطرف الأول] و[الطرف الثاني].\n\n# محل العقد\nاتفق الطرفان على [موضوع العقد].\n';
      openModal({
        title: isEdit ? `تحرير نموذج العقد: ${modele.label}` : 'إنشاء نموذج عقد جديد',
        icon: 'list',
        wide: true,
        bodyHtml: `
          <p class="explain">هذا <strong>نموذج عقد</strong> يحدّد البنود والصياغة والمتغيرات بصيغة <code># عنوان البند</code> و<code>[اسم المتغير]</code>. تعديله لا يغيّر المسوّدات السابقة ولا يمسّ قالب Word المرجعي الموحّد.</p>
          <form id="modelEditorForm" class="stack" style="gap:10px;">
            <div class="ce-form-grid">
              <label class="formlabel">اسم النموذج *<input name="label" required value="${esc(isEdit ? modele.label : '')}" placeholder="مثال: عقد إيجار تجاري — بنود المكتب" /></label>
              <label class="formlabel">نوع العقد
                <select name="type_label">
                  ${actTypes.map((t) => `<option value="${esc(t)}" ${t === defaultType ? 'selected' : ''}>${esc(t)}</option>`).join('')}
                  ${!actTypes.includes(defaultType) ? `<option value="${esc(defaultType)}" selected>${esc(defaultType)}</option>` : ''}
                </select>
              </label>
            </div>
            <div class="inline" style="justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <div class="inline" style="gap:6px;">
                <button class="btn outline small" type="button" id="mdlInsClause">+ بند</button>
                <button class="btn outline small" type="button" id="mdlInsVar">+ [متغير]</button>
              </div>
              <span class="muted" id="mdlStats" style="font-size:12.5px;"></span>
            </div>
            <textarea name="markdown" id="mdlMarkdown" class="ce-md-area" style="min-height:280px;" required>${esc(defaultMd)}</textarea>
          </form>
        `,
        footHtml: `<button class="btn primary" type="submit" form="modelEditorForm">${isEdit ? 'حفظ التعديلات على النموذج' : 'حفظ النموذج الجديد'}</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
        onMount(content, { setError, close }) {
          const area = content.querySelector('#mdlMarkdown');
          const stats = content.querySelector('#mdlStats');
          const updateStats = () => {
            const text = area.value || '';
            const clausesCount = (text.match(/^#\s+.+$/gm) || []).length;
            const varsSet = new Set();
            const re = /\[([^\[\]\n]{1,60})\]/g;
            let m;
            while ((m = re.exec(text)) !== null) varsSet.add(m[1].trim());
            stats.textContent = `${clausesCount} بند · ${varsSet.size} متغير فريد`;
          };
          updateStats();
          area.oninput = updateStats;

          content.querySelector('#mdlInsClause').onclick = () => {
            area.value += (area.value.endsWith('\n') ? '\n' : '\n\n') + '# عنوان البند الجديد\nنص البند مع [اسم المتغير].\n';
            updateStats();
            area.focus();
          };
          content.querySelector('#mdlInsVar').onclick = () => {
            const start = area.selectionStart || area.value.length;
            const end = area.selectionEnd || start;
            const tok = '[اسم المتغير]';
            area.value = area.value.slice(0, start) + tok + area.value.slice(end);
            updateStats();
            area.focus();
            area.setSelectionRange(start + 1, start + tok.length - 1);
          };

          content.querySelector('#modelEditorForm').onsubmit = async (ev) => {
            ev.preventDefault();
            try {
              const fd = new FormData(ev.currentTarget);
              const payload = {
                label: String(fd.get('label') || '').trim(),
                type_label: String(fd.get('type_label') || '').trim(),
                markdown: area.value,
              };
              const res = isEdit
                ? await CE.call('modele_update', { modele_id: modele.id, ...payload })
                : await CE.call('modele_create', payload);
              getState().meta.modeles = res.modeles;
              toast(isEdit ? 'تم تحديث نموذج العقد' : 'تم إنشاء نموذج العقد وحفظه');
              close();
              if (onSaved) await onSaved(res.modele);
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    async function openClauseLibraryModal() {
      const res = await CE.call('search_clauses', { query: '', limit: 40 });
      const frozen = !!(getState().depotDetail.draft && getState().depotDetail.draft.frozen);
      openModal({
        title: 'مكتبة البنود القابلة لإعادة الاستخدام',
        icon: 'list',
        wide: true,
        bodyHtml: `
          <input type="search" id="clLibSearch" placeholder="ابحث في البنود السابقة…" style="width:100%;height:38px;padding:0 12px;margin-bottom:12px;" />
          <div id="clLibList" class="stack"></div>
        `,
        footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
        onMount(content, { setError, close }) {
          const renderRows = (rows) => {
            const host = content.querySelector('#clLibList');
            host.innerHTML = rows.length
              ? rows.map((r) => `
                  <div class="rowitem">
                    <div class="itemText"><b>${esc(r.title || 'بند')}</b><small>${esc(String(r.body || '').slice(0, 140))}…</small></div>
                    ${!frozen ? `<button class="btn ghost small" type="button" data-add-lib-idx="${rows.indexOf(r)}">إدراج</button>` : ''}
                  </div>
                `).join('')
              : `<div class="muted" style="padding:14px;">لا توجد بنود مطابقة.</div>`;
            host.querySelectorAll('[data-add-lib-idx]').forEach((btn) => {
              btn.onclick = async () => {
                const chosen = rows[Number(btn.dataset.addLibIdx)];
                try {
                  await CE.call('clause_add', { depot_id: getState().depotId, title: chosen.title, body: chosen.body });
                  getState().dirtyMd = false;
                  toast('تم إدراج البند في العقد');
                  close();
                  await refresh();
                } catch (err) {
                  setError(err.message);
                }
              };
            });
          };
          renderRows(res.rows || []);
          content.querySelector('#clLibSearch').oninput = async (ev) => {
            const r = await CE.call('search_clauses', { query: ev.target.value, limit: 40 });
            renderRows(r.rows || []);
          };
        },
      });
    }

    // ------------------------------------------------------------ Backup & Audit Export Center
    function openBackupModal() {
      openModal({
        title: 'النسخ الاحتياطي وتصدير سجل التدقيق',
        icon: 'save',
        bodyHtml: `
          <p class="explain">تُنشأ النسخة مباشرةً من محرك Python (` + '`engine.backup()`' + `) وتشمل قاعدة البيانات والخزنة وبصمة التحقق SHA-256.</p>
          <div class="stack">
            <button class="rowitem" type="button" id="bkCreateBtn">
              <div class="itemText"><b>إنشاء وتنزيل نسخة احتياطية كاملة</b><small>نسخة مشفّرة عند تفعيل الخزنة، وإلا ZIP غير مشفّر</small></div>
              ${ic('download', 17)}
            </button>
            <button class="rowitem" type="button" id="bkVerifyBtn">
              <div class="itemText"><b>فحص سلامة ملف نسخة احتياطية</b><small>التحقق من البنية وبصمة SHA-256</small></div>
              ${ic('checkCircle', 17)}
            </button>
            <button class="rowitem" type="button" id="bkAuditBtn">
              <div class="itemText"><b>تصدير سجل التدقيق الكامل (JSON)</b><small>سلسلة البصمات والأسباب والإصدارات</small></div>
              ${ic('list', 17)}
            </button>
          </div>
          <div id="bkVerifyOut" style="margin-top:12px;"></div>
        `,
        footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
        onMount(content, { setError }) {
          content.querySelector('#bkCreateBtn').onclick = async () => {
            try {
              const res = await CE.call('backup_create');
              downloadBase64(res.content_b64, res.filename, res.mime);
              toast(res.info && res.info.warning ? res.info.warning : `تم إنشاء النسخة المشفّرة (${fmtBytes(res.bytes)})`, res.info && res.info.warning ? 'error' : undefined);
            } catch (err) {
              setError(err.message);
            }
          };
          content.querySelector('#bkVerifyBtn').onclick = () => {
            document.getElementById('ceBackupVerifyInput').click();
          };
          content.querySelector('#bkAuditBtn').onclick = async () => {
            try {
              const res = await CE.call('audit_export', { depot_id: getState().depotId });
              downloadBase64(res.content_b64, res.filename, res.mime);
              toast('تم تصدير سجل التدقيق');
            } catch (err) {
              setError(err.message);
            }
          };
        },
      });
    }

    async function handleBackupVerifyFile(file) {
      try {
        const content_b64 = await fileToBase64(file);
        const out = document.getElementById('bkVerifyOut');
        let msg = '';
        if (String(file.name || '').toLowerCase().endsWith('.ceb')) {
          const pass = window.prompt('أدخل عبارة مرور النسخة المشفّرة للتحقق من الاستعادة:') || '';
          const res = await CE.call('backup_restore_check', { content_b64, passphrase: pass });
          msg = `نجح اختبار الاستعادة المعزولة للنسخة المشفّرة (${res.report && res.report.files != null ? res.report.files : 0} ملف)`;
        } else {
          const res = await CE.call('backup_verify', { content_b64 });
          msg = `اجتازت النسخة فحص الاستعادة المعزولة (${res.entries} عنصر · ${fmtBytes(res.bytes)} · SHA-256: ${res.sha256.slice(0, 16)}…)`;
        }
        if (out) out.innerHTML = `<div class="notice">${esc(msg)}</div>`;
        toast(msg);
      } catch (err) {
        toast(err.message, 'error');
      }
    }

    return {
      openClauseModal,
      openClauseRuleModal,
      openVarPropertiesModal,
      openSnapshotDiffModal,
      openGrammarModal,
      openLinguistModal,
      openPartiesModal,
      triggerDocxImport,
      handleDocxImportFile,
      openSaveModelModal,
      openModelEditorModal,
      openClauseLibraryModal,
      openBackupModal,
      handleBackupVerifyFile,
    };
  }

  g.createMatnFeatures = makeFeatures;
})(globalThis);
