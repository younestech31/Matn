(function () {
  'use strict';

  const { esc, toast } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  M.views.dashboard = async function renderDashboard(root) {
    const data = await CE.call('dashboard', { limit: 15 });
    M.state.depots = data.depots || [];
    const wq = data.work_queue || { items: [], total: 0, counts: {} };
    const rq = data.approval_queue || { rows: [], count: 0 };
    const rec = data.reception || { total: 0, with_missing: 0, stale: 0 };
    const parity = data.parity || {};
    const auditOk = data.audit && data.audit.ok;
    const numOk = data.numbering && data.numbering.ok;

    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner">
          <div class="ce-head">
            <div>
              <h1>لوحة القيادة</h1>
              <p>${esc((data.identity && data.identity.name_ar) || 'مكتب التوثيق')}${(data.identity && data.identity.wilaya) ? ` — ${esc(data.identity.wilaya)}` : ''} · متابعة الملفات والاعتمادات والسجل</p>
            </div>
            <div class="ce-actions">
              <button class="btn outline" type="button" id="dashRefresh">${ic('clock', 15)}<span>تحديث</span></button>
              <button class="btn primary" type="button" id="dashNew">${ic('plus', 15)}<span>استقبال ملف جديد</span></button>
            </div>
          </div>

          <div class="ce-kpis">
            <div class="ce-kpi ${wq.total ? 'warn' : 'ok'}">
              <span>مهام اليوم</span>
              <strong>${wq.total}</strong>
              <small>${wq.counts.missing || 0} نواقص · ${wq.counts.approve || 0} للاعتماد · ${wq.counts.index || 0} للفهرسة</small>
            </div>
            <div class="ce-kpi ${rq.count ? 'warn' : ''}">
              <span>طابور الاعتماد</span>
              <strong>${rq.count}</strong>
              <small>${rq.ready || 0} جاهز للاعتماد</small>
            </div>
            <div class="ce-kpi">
              <span>ملفات الاستقبال النشطة</span>
              <strong>${rec.total}</strong>
              <small>${rec.with_missing} بنواقص · ${rec.stale} متأخرة</small>
            </div>
            <div class="ce-kpi">
              <span>نماذج العقود</span>
              <strong>${data.modeles_count != null ? data.modeles_count : (M.state.meta.modeles || []).length}</strong>
              <small>بنود وصياغات قابلة للحفظ</small>
            </div>
            <div class="ce-kpi ${parity.all_identical ? 'ok' : 'warn'}">
              <span>قوالب Word الرسمية</span>
              <strong>${parity.installed || 0} / ${parity.extracted_files || 0}</strong>
              <small>${parity.all_identical ? 'ثابتة ومطابقة (SHA-256)' : 'تحتاج تثبيت أو تحقق'}</small>
            </div>
            <div class="ce-kpi ${auditOk && numOk ? 'ok' : 'warn'}">
              <span>سلامة السلاسل</span>
              <strong>${auditOk && numOk ? 'سليمة' : 'تنبيه'}</strong>
              <small>التدقيق: ${auditOk ? '✓' : '✗'} · الترقيم: ${numOk ? '✓' : '✗'}</small>
            </div>
          </div>

          ${
            !M.state.depots.length
              ? `<div class="ce-card" style="margin-bottom:14px;">
                  <div class="ce-card-head">
                    <h2>${ic('house', 18)}<span>بداية المكتب النظيفة</span></h2>
                    <span class="ce-tag ok">قاعدة حقيقية فارغة</span>
                  </div>
                  <p class="explain">تبدأ قاعدة البيانات دون ملفات تجريبية مفروضة. أدخل هوية المكتب ثم سجّل أول ملف إيداع فعلي، أو حمّل مثالًا تجريبيًا للمعاينة فقط إذا رغبت.</p>
                  <div class="inline" style="gap:8px;flex-wrap:wrap;margin-top:10px;">
                    <button class="btn primary small" type="button" id="dashEmptyIdentity">${ic('house', 15)}<span>إعداد هوية المكتب</span></button>
                    <button class="btn outline small" type="button" id="dashEmptyNew">${ic('plus', 15)}<span>تسجيل أول ملف</span></button>
                    <button class="btn ghost small" type="button" id="dashLoadDemoBtn">${ic('doc', 15)}<span>تحميل بيانات تجريبية للمعاينة</span></button>
                  </div>
                </div>`
              : ''
          }

          <div class="ce-grid-2">
            <div class="ce-card">
              <div class="ce-card-head">
                <h2>${ic('listCheck', 18)}<span>قائمة العمل اليومية</span></h2>
                <button class="btn outline small" type="button" data-go-screen="reception">كل الملفات</button>
              </div>
              ${
                wq.items && wq.items.length
                  ? `<div class="ce-table-wrap"><table class="ce-table">
                      <thead><tr><th>المرجع</th><th>الأطراف</th><th>المطلوب</th><th>الحالة</th><th></th></tr></thead>
                      <tbody>
                        ${wq.items.map((item) => `
                          <tr>
                            <td><span class="mono">#${esc(item.ref_no)}</span></td>
                            <td><strong>${esc(item.party1)}</strong>${item.party2 ? ` <span class="muted">× ${esc(item.party2)}</span>` : ''}</td>
                            <td><div>${esc(item.action)}</div><small class="muted">${esc(item.reason)}</small></td>
                            <td><span class="ce-tag ${M.stateTagClass(item.state)}">${esc(item.state_label)}</span></td>
                            <td><button class="btn ghost small" type="button" data-open-depot="${item.depot_id}">فتح</button></td>
                          </tr>
                        `).join('')}
                      </tbody>
                    </table></div>`
                  : `<div class="ce-empty">لا توجد مهام معلقة حاليًا.</div>`
              }
            </div>

            <div>
              <div class="ce-card">
                <div class="ce-card-head">
                  <h2>${ic('checkCircle', 18)}<span>مسوّدات بانتظار الاعتماد</span></h2>
                </div>
                ${
                  rq.rows && rq.rows.length
                    ? rq.rows.map((r) => `
                        <div class="ce-doc-row">
                          <div>
                            <strong>#${esc(r.ref_no)} — ${esc(r.party1)}</strong>
                            <div class="muted">${esc(r.type_label)} · الإصدار ${r.revision}${r.working_copy_up_to_date ? ' · نسخة العمل مطابقة' : ''}</div>
                            ${r.blocking.length ? `<div class="inline-hint">${esc(r.blocking[0])}</div>` : ''}
                          </div>
                          <button class="btn ${r.approvable ? 'primary' : 'outline'} small" type="button" data-open-depot="${r.depot_id}">
                            ${r.approvable ? 'جاهز للاعتماد' : 'فتح المسوّدة'}
                          </button>
                        </div>
                      `).join('')
                    : `<div class="muted">لا توجد مسوّدات غير معتمدة حاليًا.</div>`
                }
              </div>

              <div class="ce-card">
                <div class="ce-card-head">
                  <h2>${ic('pen', 18)}<span>مسوّدات مكتملة وجاهزة لنسخة العمل / الاعتماد</span></h2>
                  <span class="ce-tag ${(data.drafts_ready || []).length ? 'ok' : ''}">${(data.drafts_ready || []).length}</span>
                </div>
                ${
                  (data.drafts_ready || []).length
                    ? data.drafts_ready.map((dr) => `
                        <div class="ce-doc-row">
                          <div>
                            <strong>#${esc(dr.ref_no || dr.depot_id)} — ${esc(dr.party1 || '')}</strong>
                            <div class="muted">${esc(dr.headline || 'جميع الحقول مكتملة')}</div>
                          </div>
                          <button class="btn outline small" type="button" data-open-depot="${dr.depot_id}">فتح للعمل</button>
                        </div>
                      `).join('')
                    : `<div class="muted">لا توجد مسوّدات مكتملة جاهزة حاليًا.</div>`
                }
              </div>

              <div class="ce-card">
                <div class="ce-card-head">
                  <h2>${ic('date', 18)}<span>مؤشرات الالتزام بالآجال</span></h2>
                  <span class="ce-tag ${((data.compliance || {}).at_risk || []).length ? 'bad' : 'ok'}">${((data.compliance || {}).at_risk || []).length ? `${data.compliance.at_risk.length} في خطر` : 'ملتزمة'}</span>
                </div>
                ${
                  ((data.compliance || {}).items || []).length
                    ? (data.compliance.items || []).slice(0, 6).map((c) => `
                        <div class="ce-doc-row">
                          <div>
                            <strong>فهرس: ${esc(c.repertoire || c.acte_id)}</strong>
                            <div class="muted">مرّ ${c.days_elapsed != null ? c.days_elapsed : 0} يومًا · الحدّ ${data.compliance.window_days || 30} يومًا</div>
                          </div>
                          <span class="ce-tag ${c.at_risk ? 'bad' : (c.registered && c.published) ? 'ok' : 'warn'}">${c.at_risk ? 'متجاوز للأجل' : (c.registered && c.published) ? 'منجَز' : 'ضمن المهلة'}</span>
                        </div>
                      `).join('')
                    : `<div class="muted">لا توجد عقود مفهرسة ضمن متابعة الآجال بعد.</div>`
                }
              </div>

              <div class="ce-card">
                <div class="ce-card-head">
                  <h2>${ic('scales', 18)}<span>حالة المطابقة والأمان</span></h2>
                </div>
                <div class="ce-doc-row">
                  <span>سلسلة التدقيق (Audit Chain)</span>
                  <span class="ce-tag ${auditOk ? 'ok' : 'bad'}">${auditOk ? 'متصلة وسليمة' : 'تلف'}</span>
                </div>
                <div class="ce-doc-row">
                  <span>سلسلة الترقيم (Numbering Chain)</span>
                  <span class="ce-tag ${numOk ? 'ok' : 'bad'}">${numOk ? 'متسلسلة وسليمة' : 'ثغرة أو خلل'}</span>
                </div>
                <div class="ce-doc-row">
                  <span>حالة القوالب المرجعية الرسمية</span>
                  <span class="ce-tag ${parity.all_identical ? 'ok' : 'warn'}">${parity.observed_rows || 0} نوعًا (${parity.installed || 0} مثبّت)</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelector('#dashRefresh').onclick = () => M.views.dashboard(root);
    root.querySelector('#dashNew').onclick = () => M.modals.openNewDepotModal();
    const emptyIdBtn = root.querySelector('#dashEmptyIdentity');
    if (emptyIdBtn) emptyIdBtn.onclick = () => M.navigate('settings');
    const emptyNewBtn = root.querySelector('#dashEmptyNew');
    if (emptyNewBtn) emptyNewBtn.onclick = () => M.modals.openNewDepotModal();
    const loadDemoBtn = root.querySelector('#dashLoadDemoBtn');
    if (loadDemoBtn) {
      loadDemoBtn.onclick = async () => {
        try {
          await CE.call('load_demo_data');
          toast('تم تحميل ملف تجريبي للمعاينة');
          await M.views.dashboard(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }
    root.querySelectorAll('[data-open-depot]').forEach((btn) => {
      btn.onclick = () => M.navigate('editor', btn.dataset.openDepot);
    });
    root.querySelectorAll('[data-go-screen]').forEach((btn) => {
      btn.onclick = () => M.navigate(btn.dataset.goScreen);
    });
  };
})();
