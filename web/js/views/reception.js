(function () {
  'use strict';

  const { esc, fmtMoney, shortDate } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  M.views.reception = async function renderReception(root) {
    const f = M.state.receptionFilter;
    const data = await CE.call('search_depots', {
      query: f.query,
      state: f.state,
      only_missing: f.only_missing,
      limit: 200,
    });
    const rows = data.rows || [];
    M.state.depots = rows;
    const ov = data.overview || {};

    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner">
          <div class="ce-head">
            <div>
              <h1>الاستقبال والمتابعة</h1>
              <p>تسجيل الإيداعات، مراقبة النواقص، إرفاق الوثائق الأصلية، وسجل المتابعة اليومية</p>
            </div>
            <div class="ce-actions">
              <button class="btn primary" type="button" id="recNew">${ic('plus', 15)}<span>إيداع جديد</span></button>
            </div>
          </div>

          <div class="ce-card">
            <div class="ce-filters">
              <input type="search" id="recQuery" placeholder="بحث برقم المرجع، الطرف الأول، الطرف الثاني، الفهرس…" value="${esc(f.query)}" />
              <select id="recState">
                <option value="">كل المراحل</option>
                ${M.state.meta.states.map((s) => `<option value="${esc(s.key)}" ${f.state === s.key ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}
              </select>
              <label class="checkbox">
                <input type="checkbox" id="recMissing" ${f.only_missing ? 'checked' : ''} />
                <span>بنواقص فقط (${ov.with_missing || 0})</span>
              </label>
              <button class="btn outline small" type="button" id="recApply">${ic('search', 15)}<span>بحث</span></button>
            </div>

            ${
              rows.length
                ? `<div class="ce-table-wrap"><table class="ce-table">
                    <thead>
                      <tr>
                        <th>المرجع</th>
                        <th>الأطراف</th>
                        <th>نوع العقد</th>
                        <th>القيمة المصرحة</th>
                        <th>تاريخ الاستقبال</th>
                        <th>الوثائق (اختياري)</th>
                        <th>المرحلة</th>
                        <th></th>
                      </tr>
                    </thead>
                    <tbody>
                      ${rows.map((r) => {
                        const dc = r.docs_completeness || {};
                        const dcCls = dc.status === 'user_confirmed' ? 'ok' : dc.status === 'has_attachments' ? 'gold' : '';
                        const dcLabel = dc.label || (r.missing_count ? 'لا توجد وثائق مرفقة' : 'توجد وثائق مرفقة');
                        return `
                        <tr>
                          <td>
                            <span class="mono">#${esc(r.ref_no)}/${esc(r.year)}</span>
                            ${r.acte ? `<div class="muted" style="font-size:11.5px;">فهرس: ${esc(r.acte.repertoire)}</div>` : ''}
                          </td>
                          <td><strong>${esc(r.party1)}</strong>${r.party2 ? `<div class="muted">${esc(r.party2)}</div>` : ''}</td>
                          <td>${esc(r.type_label || '—')}</td>
                          <td class="num">${fmtMoney(r.declared_value)}</td>
                          <td class="num">${shortDate(r.received_at)}</td>
                          <td><span class="ce-tag ${dcCls}">${esc(dcLabel)}</span></td>
                          <td><span class="ce-tag ${M.stateTagClass(r.state)}">${esc(r.state_label)}</span></td>
                          <td>
                            <div class="inline" style="gap:6px;">
                              <button class="btn outline small" type="button" data-rec-followup="${r.id}">متابعة</button>
                              <button class="btn primary small" type="button" data-rec-open="${r.id}">فتح</button>
                            </div>
                          </td>
                        </tr>
                      `; }).join('')}
                    </tbody>
                  </table></div>`
                : `<div class="ce-empty">لا توجد ملفات مطابقة للبحث الحالي.</div>`
            }
          </div>
        </div>
      </div>
    `;

    const apply = () => {
      M.state.receptionFilter.query = root.querySelector('#recQuery').value.trim();
      M.state.receptionFilter.state = root.querySelector('#recState').value;
      M.state.receptionFilter.only_missing = root.querySelector('#recMissing').checked;
      M.views.reception(root);
    };
    root.querySelector('#recApply').onclick = apply;
    root.querySelector('#recState').onchange = apply;
    root.querySelector('#recMissing').onchange = apply;
    root.querySelector('#recQuery').onkeydown = (e) => {
      if (e.key === 'Enter') apply();
    };
    root.querySelector('#recNew').onclick = () => M.modals.openNewDepotModal();
    root.querySelectorAll('[data-rec-open]').forEach((btn) => {
      btn.onclick = () => M.navigate('editor', btn.dataset.recOpen);
    });
    root.querySelectorAll('[data-rec-followup]').forEach((btn) => {
      btn.onclick = () => M.modals.openFollowupModal(Number(btn.dataset.recFollowup));
    });
  };
})();
