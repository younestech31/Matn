(function () {
  'use strict';

  const { esc, toast } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  M.views.editor = async function renderEditor(root) {
    const state = M.state;
    const parts = M.editorParts;
    await parts.ensureDepotList();
    if (!state.depotId) {
      root.innerHTML = `
        <div class="ce-screen">
          <div class="ce-screen-inner">
            <div class="ce-card ce-empty">
              <h3>لا توجد ملفات عقود بعد</h3>
              <p>تبدأ قاعدة المكتب نظيفة دون بيانات وهمية. سجّل ملف إيداع جديد لتبدأ الصياغة، أو أضف بيانات تجريبية للمعاينة.</p>
              <div class="inline" style="gap:10px;justify-content:center;flex-wrap:wrap;margin-top:14px;">
                <button class="btn primary" type="button" id="emptyNewBtn">${ic('plus', 16)}<span>إيداع جديد</span></button>
                <button class="btn outline" type="button" id="emptyIdentityBtn">${ic('house', 16)}<span>إعداد هوية المكتب</span></button>
                <button class="btn ghost" type="button" id="emptyLoadDemoBtn">${ic('doc', 16)}<span>تحميل بيانات تجريبية</span></button>
              </div>
            </div>
          </div>
        </div>`;
      root.querySelector('#emptyNewBtn').onclick = () => M.modals.openNewDepotModal();
      root.querySelector('#emptyIdentityBtn').onclick = () => M.navigate('settings');
      root.querySelector('#emptyLoadDemoBtn').onclick = async () => {
        try {
          const res = await CE.call('load_demo_data');
          state.depotId = res.depot_id;
          toast('تم تحميل ملف تجريبي للمعاينة');
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
      return;
    }

    const detail = await CE.call('depot_detail', { depot_id: state.depotId });
    state.depotDetail = detail;
    if (!state.dirtyMd) {
      state.draftMd = (detail.draft && detail.draft.markdown) || '';
    }

    const depot = detail.depot;
    const acte = detail.acte;
    const draft = detail.draft;
    const clauses = detail.clauses || [];
    const vars = detail.variables || [];
    const excluded = new Set(detail.excluded || []);
    const readiness = detail.readiness;
    const isFrozen = !!(draft && draft.frozen);

    const varValueMap = {};
    vars.forEach((v) => {
      varValueMap[v.name] = v.value || '';
    });

    const filteredVars = vars.filter((v) => {
      if (!state.varSearch) return true;
      return v.name.toLowerCase().includes(state.varSearch.toLowerCase()) || (v.value || '').toLowerCase().includes(state.varSearch.toLowerCase());
    });

    const filledCount = vars.filter((v) => String(v.value || '').trim().length > 0).length;
    const pct = vars.length ? Math.round((filledCount / vars.length) * 100) : 100;
    const blockingCount = readiness ? readiness.blocking.length : 0;

    const clauseMeta = detail.clause_meta || {};
    const clauseRules = detail.clause_rules || {};
    const ruleHidden = new Set(detail.rule_hidden || []);

    const wc = detail.working_copy || {};
    const signing = detail.signing || {};
    const signingCount = (signing.dates || []).length;
    const approvable = !!(readiness && readiness.approvable);

    root.innerHTML = `
      <div class="ce-file-strip">
        <div class="ce-file-meta">
          <select id="activeDepotSel" aria-label="اختر ملف العقد">
            ${state.depots.map((d) => `<option value="${d.id}" ${d.id === state.depotId ? 'selected' : ''}>#${d.ref_no} — ${esc(d.party1)}${d.party2 ? ' × ' + esc(d.party2) : ''}</option>`).join('')}
          </select>
          <span class="ce-tag ${M.stateTagClass(depot.state)}">${esc(detail.state_label)}</span>
          ${draft ? `<span class="ce-tag gold">الإصدار R${draft.revision_no || 1}${isFrozen ? ' · مقفول' : ''}</span>` : ''}
          ${
            draft && !isFrozen
              ? wc.up_to_date
                ? `<span class="ce-tag ok" title="بصمة نسخة العمل مطابقة للمسوّدة الحالية">نسخة العمل مطابقة</span>`
                : wc.downloaded
                  ? `<span class="ce-tag bad" title="${esc(wc.reason || '')}">نسخة العمل منتهية بعد التعديل</span>`
                  : `<span class="ce-tag warn">نسخة العمل غير محمّلة</span>`
              : ''
          }
          ${acte ? `<span class="muted">فهرس: <bdi dir="ltr">${esc(acte.repertoire)}</bdi></span>` : `<span class="muted">${depot.is_approved ? 'معتمد — بانتظار الفهرسة' : 'قبل الفهرسة'}</span>`}
        </div>
        <div class="inline" style="gap:8px;flex-wrap:wrap;">
          <div class="ce-seg" role="tablist">
            <button type="button" data-mode="paper" class="${state.editorMode === 'paper' ? 'on' : ''}">ورقة العقد</button>
            <button type="button" data-mode="markdown" class="${state.editorMode === 'markdown' ? 'on' : ''}">تحرير النص</button>
            <button type="button" data-mode="lifecycle" class="${state.editorMode === 'lifecycle' ? 'on' : ''}">المراحل والوثائق</button>
          </div>
          ${draft ? `<button class="btn outline small" type="button" id="btnPrintA4" title="معاينة وطباعة A4">${ic('print', 15)}<span>طباعة</span></button>` : ''}
          ${
            draft && !isFrozen
              ? `<button class="btn outline small" type="button" id="btnSaveDraft">${ic('save', 15)}<span>${state.dirtyMd ? 'حفظ التعديلات *' : 'حفظ المسوّدة'}</span></button>
                 <button class="btn outline small" type="button" id="btnSigningDates" title="ترتيب تواريخ الإمضاء وتحديد تاريخ العقد">${ic('date', 15)}<span>الإمضاء (${signingCount})</span></button>
                 <button class="btn outline small" type="button" id="btnDownloadWorkingCopy" title="توليد وتحميل نسخة عمل Word للمراجعة دون تجميد المسوّدة">${ic('download', 15)}<span>نسخة العمل</span></button>
                 <button class="btn ${approvable ? 'primary' : 'outline'} small" type="button" id="btnApprove" title="${esc((readiness && readiness.blocking && readiness.blocking[0] && readiness.blocking[0].message) || 'اعتماد النسخة الموقّعة وتجميد المسوّدة')}">${ic('checkCircle', 15)}<span>اعتماد</span></button>`
              : ''
          }
          ${
            draft && isFrozen
              ? `<button class="btn outline small" type="button" id="btnNewRev">${ic('copy', 15)}<span>فتح مراجعة جديدة</span></button>`
              : ''
          }
          ${
            depot.is_approved && !depot.is_indexed
              ? `<button class="btn primary small" type="button" id="btnIndexNow">${ic('listCheck', 15)}<span>فهرسة العقد</span></button>`
              : ''
          }
          ${
            depot.is_approved && depot.is_indexed
              ? `<button class="btn primary small" type="button" id="btnExportDocx">${ic('download', 15)}<span>تصدير رسمي</span></button>`
              : ''
          }
        </div>
      </div>

      <div class="desk">
        <aside id="outline" class="rail right" aria-label="لوحة بنود العقد">
          <div class="railTitle">
            <div class="titleline">
              <strong>فهرس البنود</strong>
              <b class="number">${clauses.length}</b>
            </div>
          </div>
          <div class="outline-scroll">
            <nav id="toc" aria-label="التنقل بين البنود">
              ${
                clauses.length
                  ? clauses.map((c) => {
                      const hasRule = !!(clauseRules[String(c.position)] && clauseRules[String(c.position)].var);
                      const isHidden = excluded.has(c.position);
                      return `
                        <div class="tocrow ${state.activeClausePos === c.position ? 'active' : ''} ${hasRule ? 'conditional' : ''} ${isHidden ? 'cond-hidden' : ''}" draggable="${draft && !isFrozen ? 'true' : 'false'}" data-drag-pos="${c.position}">
                          <button class="goto" type="button" data-goto-clause="${c.position}" title="${esc(c.title)}${ruleHidden.has(c.position) ? ' (مخفي بالشرط)' : ''}">
                            <span class="num">${c.position + 1}</span>
                            <span class="toc-title">${esc(c.title || 'بند بدون عنوان')}</span>
                          </button>
                          ${draft && !isFrozen ? `<button class="clause-mini-btn" type="button" data-edit-clause="${c.position}" title="تحرير البند">${ic('pen', 13)}</button>` : ''}
                          ${draft && !isFrozen ? `<button class="clause-mini-btn" type="button" data-clause-menu="${c.position}" title="خيارات البند">${ic('more', 14)}</button>` : ''}
                        </div>
                      `;
                    }).join('')
                  : `<div class="muted" style="padding:10px 6px;font-size:13px;">${draft ? 'أضف بندًا جديدًا أو استخدم <code># اسم البند</code>.' : 'لا توجد مسوّدة بعد.'}</div>`
              }
            </nav>
            ${draft && !isFrozen ? `<button class="addSect" type="button" id="btnAddClause">${ic('plus', 16)}<span>إضافة بند</span></button>` : ''}

            <div class="toolgroup">
              <div class="sectionlabel">أدوات المستند</div>
              ${draft ? `<button type="button" id="toolSource">${ic('code', 17)}<span>المصدر النصّي</span></button>` : ''}
              <button type="button" id="toolParties">${ic('users', 17)}<span>سجل الأطراف</span></button>
              <button type="button" id="toolGrammar">${ic('scales', 17)}<span>صياغة قانونية وتفقيط</span></button>
              ${draft ? `<button type="button" id="toolLinguist">${ic('checkCircle', 17)}<span>المساعد اللغوي المحلي</span></button>` : ''}
              ${draft && !isFrozen ? `<button type="button" id="toolImportDocx">${ic('upload', 17)}<span>استيراد Word</span></button>` : ''}
              ${draft && !isFrozen ? `<button type="button" id="toolClauseLib">${ic('list', 17)}<span>مكتبة البنود</span></button>` : ''}
              ${draft ? `<button type="button" id="toolSaveModel">${ic('list', 17)}<span>حفظ كنموذج عقد</span></button>` : ''}
              <button type="button" id="toolGoModels">${ic('grid', 17)}<span>إدارة نماذج العقود</span></button>
              <button type="button" id="toolBackup">${ic('save', 17)}<span>النسخ الاحتياطي والتدقيق</span></button>
            </div>
            <div class="toolgroup">
              <div class="sectionlabel">سير العمل والاعتماد</div>
              <button type="button" id="toolSigningDates">${ic('date', 17)}<span>تواريخ الإمضاء المرتبة (${signingCount})</span></button>
              <button type="button" id="toolLifecycle">${ic('listCheck', 17)}<span>مراحل الملف والبوابات</span></button>
              <button type="button" id="toolSnapshots">${ic('clock', 17)}<span>سجل اللقطات والمقارنة</span></button>
              <button type="button" id="toolRevisions">${ic('copy', 17)}<span>الإصدارات والاعتمادات</span></button>
              <button type="button" id="toolPreviewReport">${ic('eye', 17)}<span>فحص قالب Word الفعلي</span></button>
              <button type="button" id="toolFollowup">${ic('date', 17)}<span>سجل المتابعة والنواقص</span></button>
              <button type="button" id="toolTimeline">${ic('link', 17)}<span>المسار الزمني</span></button>
            </div>
          </div>
          <div class="railFoot">
            <button class="btn outline small" type="button" id="railBackReception">${ic('folder', 15)}<span>الاستقبال</span></button>
            <button class="iconbtn help" type="button" id="railHelpBtn" title="قواعد الصياغة">${ic('help', 18)}</button>
          </div>
        </aside>

        <main class="workspace">
          <div class="toolbar">
            <div class="toolset">
              ${
                draft && !isFrozen
                  ? `<button class="iconbtn" type="button" id="tbUndo" title="تراجع (استعادة اللقطة السابقة)" ${(detail.snapshots || []).length < 2 ? 'disabled' : ''}>${ic('redo', 16)}</button>
                     <span class="divider"></span>
                     <button class="iconbtn" type="button" id="tbBold" title="نص عريض (**...**)">${ic('bold', 16)}</button>
                     <button class="iconbtn" type="button" id="tbAlign" title="محاذاة البند النشط" style="width:42px;gap:2px;">${ic((clauseMeta[String(state.activeClausePos)] || {}).align || 'right', 16)}${ic('down', 11)}</button>
                     <span class="divider"></span>
                     <button class="chipbtn" type="button" id="btnInsertVar">${ic('braces', 15)}<span>إدراج حقل</span></button>
                     ${state.editorMode === 'markdown' ? `<button class="chipbtn" type="button" id="btnInsertClause">${ic('plus', 15)}<span># بند</span></button>` : ''}`
                  : `<span class="muted" style="font-size:13px;">${esc((detail.type && detail.type.label_ar) || 'ملف عقد')}</span>`
              }
            </div>
            <div class="toolset zoomset" dir="ltr">
              <button class="iconbtn" type="button" id="zOut" title="تصغير">${ic('minus', 15)}</button>
              <button type="button" id="zReset" title="إعادة الحجم">${Math.round(state.zoom * 100)}%</button>
              <button class="iconbtn" type="button" id="zIn" title="تكبير">${ic('plus', 15)}</button>
            </div>
          </div>

          <div id="paperScroll">
            <div class="paperpad">
              ${parts.renderEditorCenter(detail, excluded, varValueMap, isFrozen, clauseMeta)}
            </div>
          </div>

          <footer class="docfoot">
            <div>
              <b>${clauses.length} بنود</b>
              <span>•</span>
              <b>${vars.length} متغيرات فريدة</b>
              ${readiness ? `<span>•</span><b>${esc(readiness.headline)}</b>` : ''}
            </div>
            <div>
              <span>${draft ? `R${draft.revision_no || 1}` : 'دون مسوّدة'}</span>
              <span>•</span>
              <span>محرك Python</span>
            </div>
          </footer>
        </main>

        <aside id="fields" class="rail left" aria-label="بيانات العقد">
          <div class="railTitle">
            <div class="titleline"><strong>المتغيرات والتدقيق</strong></div>
            ${draft && !isFrozen ? `<button class="small-add" type="button" id="btnAddField" title="إضافة متغير جديد للبند">${ic('plus', 15)}<span>حقل</span></button>` : ''}
          </div>
          <div class="tabs">
            <button type="button" class="${state.leftTab === 'vars' ? 'on' : ''}" data-ltab="vars">
              <span>الحقول</span>
              <b class="number">${vars.length}</b>
            </button>
            <button type="button" class="${state.leftTab === 'audit' ? 'on' : ''}" data-ltab="audit">
              <span>الجاهزية</span>
              <b id="auditBadge" class="${blockingCount ? 'warn' : ''}">${blockingCount ? blockingCount : '✓'}</b>
            </button>
          </div>
          ${
            state.leftTab === 'vars'
              ? `
                <div id="fieldSearchBar">
                  <label class="search">
                    ${ic('search', 16)}
                    <input id="varSearchInput" placeholder="بحث في المتغيرات…" value="${esc(state.varSearch)}" />
                  </label>
                </div>
                <div class="field-scroll">
                  ${
                    filteredVars.length
                      ? filteredVars.map((v) => {
                          const empty = !String(v.value || '').trim();
                          const hasErr = detail.validation && detail.validation.errors.find((e) => e.name === v.name && e.reason !== 'empty');
                          const bound = detail.party_bindings && detail.party_bindings[v.name];
                          return `
                            <div class="fieldrow">
                              <div class="field-label">
                                <label title="${esc(v.name)}">${esc(v.name)}${bound ? ' <span class="clause-rule-dot" title="مرتبط بسجل الأطراف">●</span>' : ''}</label>
                                <div class="field-actions">
                                  <button type="button" class="countLink ${empty ? 'zero' : ''}" data-var-props="${esc(v.name)}" title="مواضع الظهور">×${v.occurrences}</button>
                                  <button type="button" class="iconbtn fieldEdit" data-var-props="${esc(v.name)}" title="خصائص المتغير">${ic('settings', 14)}</button>
                                </div>
                              </div>
                              <div style="display:flex;gap:6px;align-items:center;margin-bottom:5px;">
                                <select class="ce-vtype-select" data-vtype-for="${esc(v.name)}" ${isFrozen ? 'disabled' : ''}>
                                  ${state.meta.variable_types.map((t) => `<option value="${esc(t.key)}" ${v.vtype === t.key ? 'selected' : ''}>${esc(t.label)}</option>`).join('')}
                                </select>
                              </div>
                              <input
                                class="field-input ${empty || hasErr ? 'invalid' : ''}"
                                data-var-input="${esc(v.name)}"
                                value="${esc(v.value || '')}"
                                placeholder="أدخل القيمة…"
                                ${isFrozen ? 'disabled' : ''}
                              />
                              ${v.vtype === 'amount' ? `<div class="inline-hint" data-amount-preview="${esc(v.name)}">${v.value ? 'جارٍ التفقيط…' : 'أدخل مبلغًا لعرض التفقيط.'}</div><div class="inline-hint">للتفقيط في نص البند (بالحروف والأرقام دائمًا): <code>[${esc(v.name)}|amount_words_with_digits]</code></div>` : ''}
                              ${v.vtype === 'amount' && state.editorMode === 'markdown' && !isFrozen ? `<button type="button" class="btn outline small" data-insert-amount-letters="${esc(v.name)}">إدراج المبلغ بالحروف والأرقام في النص</button>` : ''}
                              ${v.vtype === 'area' ? `<div class="inline-hint" data-area-preview="${esc(v.name)}">${v.value ? 'جارٍ التفقيط…' : 'أدخل المساحة بالمتر المربع لعرض التفقيط.'}</div><div class="inline-hint">للتفقيط في نص البند (بالحروف والأرقام دائمًا): <code>[${esc(v.name)}|area_words_with_digits]</code></div>` : ''}
                              ${hasErr ? `<div class="inline-hint">${esc(hasErr.message)}</div>` : ''}
                            </div>
                          `;
                        }).join('')
                      : `<div class="muted" style="padding:18px 4px;font-size:13px;">${draft ? 'لا توجد متغيرات بصيغة <code>[اسم المتغير]</code> في هذا النص.' : 'ابدأ المسوّدة أولًا لظهور الحقول.'}</div>`
                  }
                </div>
                <div class="progressBox">
                  <div class="progress-title">
                    <span>اكتمال المتغيرات</span>
                    <b>${filledCount}/${vars.length} (${pct}%)</b>
                  </div>
                  <div class="progressTrack"><div id="progress" style="width:${pct}%"></div></div>
                </div>
              `
              : `
                <div class="field-scroll" style="padding-top:4px;">
                  ${
                    readiness
                      ? `
                        <div class="auditTop ${blockingCount ? 'alert' : ''}">
                          <h3>${ic(blockingCount ? 'warn' : 'checkCircle', 18)}<span>${esc(readiness.headline)}</span></h3>
                          <p>${depot.is_approved ? 'المسوّدة معتمدة ومختومة ببصمة الإشهاد.' : blockingCount ? 'أكمل النواقص التالية أو حمّل نسخة العمل للمراجعة قبل الاعتماد.' : 'المسوّدة ونسخة العمل مستوفيتان وجاهزتان للاعتماد والتوقيع.'}</p>
                        </div>
                        <div class="issue ${wc.up_to_date ? 'pass' : ''}">
                          ${ic(wc.up_to_date ? 'checkCircle' : 'warn', 16)}
                          <div>
                            <strong>نسخة العمل للمراجعة</strong>
                            <div class="muted">${wc.up_to_date ? `مطابقة للمسوّدة الحالية (${esc(String(wc.current_fingerprint || '').slice(0, 12))}…)` : esc(wc.reason || 'لم تُحمَّل نسخة العمل بعد')}</div>
                            ${!isFrozen ? `<button class="btn outline small" type="button" id="railWorkingCopyBtn" style="margin-top:6px;">تحميل نسخة العمل (Word)</button>` : ''}
                          </div>
                        </div>
                        <div class="issue ${signing.date ? 'pass' : ''}">
                          ${ic('date', 16)}
                          <div>
                            <strong>تاريخ العقد (${esc(signing.rule_label || 'آخر تاريخ إمضاء')})</strong>
                            <div class="muted">${signing.date ? `${esc(signing.date)} (${signingCount} تواريخ مسجّلة)` : 'لم تُسجَّل تواريخ إمضاء بعد'}</div>
                            ${!isFrozen ? `<button class="btn ghost small" type="button" id="railSigningDatesBtn" style="margin-top:4px;">إدارة تواريخ الإمضاء</button>` : ''}
                          </div>
                        </div>
                        ${readiness.blocking.map((b) => `<div class="issue">${ic('warn', 16)}<div><strong>${esc(b.field || 'المسوّدة')}</strong><div class="muted">${esc(b.message)}</div></div></div>`).join('')}
                        ${readiness.warnings.map((w) => `<div class="issue">${ic('warn', 16)}<div>${esc(w.message)}</div></div>`).join('')}
                        ${!blockingCount && !readiness.warnings.length ? `<div class="issue pass">${ic('checkCircle', 16)}<span>لا توجد أخطاء أو تحذيرات في الصياغة.</span></div>` : ''}
                      `
                      : `<div class="muted" style="padding:18px 4px;font-size:13px;">اختر نموذجًا وابدأ المسوّدة لتقييم الجاهزية فورًا.</div>`
                  }
                  <div class="auditSub"><strong>بوابات المرحلة الحالية</strong></div>
                  ${(detail.transitions || []).map((t) => `
                    <div class="issue ${t.ok ? 'pass' : ''}">
                      ${ic(t.ok ? 'checkCircle' : 'warn', 16)}
                      <div>
                        <strong>${esc(t.label)}</strong>
                        ${t.reasons.map((rsn) => `<div class="inline-hint">${esc(rsn)}</div>`).join('')}
                      </div>
                    </div>
                  `).join('')}
                </div>
              `
          }
        </aside>
      </div>
    `;

    parts.bindEditorEvents(root, detail, isFrozen);
  };
})();
