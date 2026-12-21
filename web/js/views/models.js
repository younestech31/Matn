(function () {
  'use strict';

  const { esc, toast } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  M.views.models = async function renderModels(root) {
    const f = M.state.modelsFilter;
    const features = M.getFeatures();
    const data = await CE.call('modeles_list', { query: f.query, type_label: f.type_label });
    const rows = data.rows || [];
    const actTypes = (M.state.meta && M.state.meta.act_types) || [];

    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner">
          <div class="ce-head">
            <div>
              <h1>نماذج العقود</h1>
              <p>مكتبة البنود والصياغات القانونية القابلة للإنشاء والتعديل والحفظ وإعادة الاستخدام في المسوّدات</p>
            </div>
            <div class="ce-actions">
              <button class="btn outline" type="button" id="mdlGoLibrary">${ic('doc', 15)}<span>القوالب المرجعية في الإعدادات</span></button>
              <button class="btn primary" type="button" id="mdlNewBtn">${ic('plus', 15)}<span>نموذج عقد جديد</span></button>
            </div>
          </div>

          <div class="notice" style="margin-bottom:14px;">
            <strong>فصل واضح بين المفهومين:</strong>
            «<strong>النموذج</strong>» هنا هو نصّ العقد وبنوده (<code># بند</code> و<code>[متغير]</code>) ويُدار بالكامل من هنا دون أي قيم شخصية.
            أما «<strong>القالب المرجعي</strong>» فهو إطار Word الرسمي الموحّد في محرك Python (الترويسة والخاتمة والخطوط) ولا يتغيّر إلا برمجيًا أو خارج البرنامج.
          </div>

          <div class="ce-card">
            <div class="ce-filters">
              <input type="search" id="mdlSearch" placeholder="ابحث باسم النموذج أو بنوده أو متغيراته…" value="${esc(f.query)}" />
              <select id="mdlTypeFilter">
                <option value="">كل أنواع العقود</option>
                ${actTypes.map((t) => `<option value="${esc(t)}" ${f.type_label === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
              </select>
              <button class="btn outline small" type="button" id="mdlApplyFilter">${ic('search', 15)}<span>تصفية</span></button>
            </div>

            ${
              rows.length
                ? `<div class="ce-table-wrap">
                    <table class="ce-table">
                      <thead>
                        <tr>
                          <th>اسم النموذج</th>
                          <th>نوع العقد</th>
                          <th>البنود</th>
                          <th>المتغيرات</th>
                          <th>المصدر</th>
                          <th>المسوّدات المرتبطة</th>
                          <th>إجراءات</th>
                        </tr>
                      </thead>
                      <tbody>
                        ${rows.map((m) => `
                          <tr>
                            <td>
                              <strong>${esc(m.label)}</strong>
                              <div class="muted" style="font-size:12px;">${esc((m.variables || []).slice(0, 4).join(' · ') || 'بلا متغيرات')}${(m.variables || []).length > 4 ? ' …' : ''}</div>
                            </td>
                            <td>${esc(m.type_label)}</td>
                            <td>${m.clause_count || 0}</td>
                            <td>${m.variable_count || 0}</td>
                            <td><span class="ce-tag ${m.source === 'local' ? 'ok' : ''}">${m.source === 'local' ? 'محلي' : 'افتراضي'}</span></td>
                            <td>${m.drafts_count ? `<span class="ce-tag warn">${m.drafts_count}</span>` : '<span class="muted">0</span>'}</td>
                            <td>
                              <div class="inline" style="gap:6px;">
                                <button class="btn outline small" type="button" data-mdl-edit="${m.id}">تحرير</button>
                                <button class="btn outline small" type="button" data-mdl-dup="${m.id}">نسخ</button>
                                <button class="btn outline small redText" type="button" data-mdl-del="${m.id}" ${m.drafts_count ? 'title="مرتبط بمسوّدات قائمة — لا يمكن حذفه"' : ''}>حذف</button>
                              </div>
                            </td>
                          </tr>
                        `).join('')}
                      </tbody>
                    </table>
                  </div>`
                : `<div class="ce-empty">لا توجد نماذج عقود مطابقة. انقر «نموذج عقد جديد» أو احفظ صياغة من محرر الملف.</div>`
            }
          </div>
        </div>
      </div>
    `;

    const applyFilter = () => {
      M.state.modelsFilter.query = root.querySelector('#mdlSearch').value.trim();
      M.state.modelsFilter.type_label = root.querySelector('#mdlTypeFilter').value;
      M.views.models(root);
    };
    root.querySelector('#mdlApplyFilter').onclick = applyFilter;
    root.querySelector('#mdlTypeFilter').onchange = applyFilter;
    root.querySelector('#mdlSearch').onkeydown = (ev) => { if (ev.key === 'Enter') applyFilter(); };
    root.querySelector('#mdlGoLibrary').onclick = () => M.navigate('library');
    root.querySelector('#mdlNewBtn').onclick = () => features.openModelEditorModal(null, () => M.views.models(root));

    root.querySelectorAll('[data-mdl-edit]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const item = await CE.call('modele_get', { modele_id: Number(btn.dataset.mdlEdit) });
          features.openModelEditorModal(item, () => M.views.models(root));
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-mdl-dup]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const res = await CE.call('modele_duplicate', { modele_id: Number(btn.dataset.mdlDup) });
          M.state.meta.modeles = res.modeles;
          toast('تم نسخ نموذج العقد');
          await M.views.models(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-mdl-del]').forEach((btn) => {
      btn.onclick = async () => {
        if (!window.confirm('هل تريد حذف هذا النموذج؟ لا تتأثر قوالب Word المرجعية أبدًا.')) return;
        try {
          const res = await CE.call('modele_delete', { modele_id: Number(btn.dataset.mdlDel) });
          M.state.meta.modeles = res.modeles;
          toast('تم حذف نموذج العقد');
          await M.views.models(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });
  };
})();
