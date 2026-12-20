(function () {
  'use strict';

  const { esc, fmtMoney, fmtBytes, shortDate, toast, openModal, closeModal, downloadBase64, fileToBase64 } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;

  const state = {
    meta: null,
    screen: 'editor',
    depotId: null,
    depots: [],
    depotDetail: null,
    editorMode: 'paper', // 'paper' | 'markdown' | 'lifecycle'
    leftTab: 'vars', // 'vars' | 'audit'
    varSearch: '',
    dirtyMd: false,
    draftMd: '',
    zoom: 1,
    activeClausePos: 0,
    receptionFilter: { query: '', state: '', only_missing: false },
    modelsFilter: { query: '', type_label: '' },
    settingsAnchor: null,
    attachTarget: null,
    alignOptions: ['right', 'justify', 'center', 'left'],
  };

  let features = null;

  function stateTagClass(key) {
    if (['APPROVED', 'EXPORTED', 'REGISTERED', 'PUBLISHED', 'DELIVERED', 'ARCHIVED'].includes(key)) return 'ok';
    if (key === 'DRAFTED' || key === 'INDEXED') return 'warn';
    return '';
  }

  function stateLabel(key) {
    const found = state.meta && state.meta.states.find((s) => s.key === key);
    return found ? found.label : key;
  }

  function renderNav() {
    document.querySelectorAll('#mainNav button').forEach((btn) => {
      btn.classList.toggle('on', btn.dataset.screen === state.screen);
    });
    const mode = document.getElementById('engineMode');
    if (mode) mode.textContent = CE.transportLabel();
  }

  async function navigate(screen, depotId) {
    if (screen === 'library') {
      screen = 'settings';
      state.settingsAnchor = 'library';
    } else if (screen !== 'settings') {
      state.settingsAnchor = null;
    }
    if (state.dirtyMd && screen !== state.screen && !window.confirm('لديك تعديلات غير محفوظة في المسوّدة. هل تريد المتابعة دون حفظ؟')) {
      return;
    }
    if (depotId != null) {
      state.depotId = Number(depotId);
    }
    state.screen = screen;
    state.dirtyMd = false;
    renderNav();
    await renderCurrentScreen();
  }

  async function renderCurrentScreen() {
    const root = document.getElementById('screenRoot');
    if (!root) return;
    try {
      if (state.screen === 'dashboard') {
        await renderDashboard(root);
      } else if (state.screen === 'reception') {
        await renderReception(root);
      } else if (state.screen === 'editor') {
        await renderEditor(root);
      } else if (state.screen === 'models') {
        await renderModels(root);
      } else if (state.screen === 'library') {
        state.screen = 'settings';
        state.settingsAnchor = 'library';
        renderNav();
        await renderSettings(root);
      } else if (state.screen === 'settings') {
        await renderSettings(root);
      }
    } catch (err) {
      root.innerHTML = `<div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card"><div class="notice warm">${esc(err.message || String(err))}</div></div></div></div>`;
      toast(err.message || String(err), 'error');
    }
  }

  /* ------------------------------------------------------------------ */
  /* 1. DASHBOARD (لوحة القيادة)                                         */
  /* ------------------------------------------------------------------ */
  async function renderDashboard(root) {
    const data = await CE.call('dashboard', { limit: 15 });
    state.depots = data.depots || [];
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
              <strong>${data.modeles_count != null ? data.modeles_count : (state.meta.modeles || []).length}</strong>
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
            !state.depots.length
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
                            <td><span class="ce-tag ${stateTagClass(item.state)}">${esc(item.state_label)}</span></td>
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

    root.querySelector('#dashRefresh').onclick = () => renderDashboard(root);
    root.querySelector('#dashNew').onclick = () => openNewDepotModal();
    const emptyIdBtn = root.querySelector('#dashEmptyIdentity');
    if (emptyIdBtn) emptyIdBtn.onclick = () => navigate('settings');
    const emptyNewBtn = root.querySelector('#dashEmptyNew');
    if (emptyNewBtn) emptyNewBtn.onclick = () => openNewDepotModal();
    const loadDemoBtn = root.querySelector('#dashLoadDemoBtn');
    if (loadDemoBtn) {
      loadDemoBtn.onclick = async () => {
        try {
          await CE.call('load_demo_data');
          toast('تم تحميل ملف تجريبي للمعاينة');
          await renderDashboard(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }
    root.querySelectorAll('[data-open-depot]').forEach((btn) => {
      btn.onclick = () => navigate('editor', btn.dataset.openDepot);
    });
    root.querySelectorAll('[data-go-screen]').forEach((btn) => {
      btn.onclick = () => navigate(btn.dataset.goScreen);
    });
  }

  /* ------------------------------------------------------------------ */
  /* 2. RECEPTION (الاستقبال والمتابعة)                                  */
  /* ------------------------------------------------------------------ */
  async function renderReception(root) {
    const f = state.receptionFilter;
    const data = await CE.call('search_depots', {
      query: f.query,
      state: f.state,
      only_missing: f.only_missing,
      limit: 200,
    });
    const rows = data.rows || [];
    state.depots = rows;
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
                ${state.meta.states.map((s) => `<option value="${esc(s.key)}" ${f.state === s.key ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}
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
                          <td><span class="ce-tag ${stateTagClass(r.state)}">${esc(r.state_label)}</span></td>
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
      state.receptionFilter.query = root.querySelector('#recQuery').value.trim();
      state.receptionFilter.state = root.querySelector('#recState').value;
      state.receptionFilter.only_missing = root.querySelector('#recMissing').checked;
      renderReception(root);
    };
    root.querySelector('#recApply').onclick = apply;
    root.querySelector('#recState').onchange = apply;
    root.querySelector('#recMissing').onchange = apply;
    root.querySelector('#recQuery').onkeydown = (e) => {
      if (e.key === 'Enter') apply();
    };
    root.querySelector('#recNew').onclick = () => openNewDepotModal();
    root.querySelectorAll('[data-rec-open]').forEach((btn) => {
      btn.onclick = () => navigate('editor', btn.dataset.recOpen);
    });
    root.querySelectorAll('[data-rec-followup]').forEach((btn) => {
      btn.onclick = () => openFollowupModal(Number(btn.dataset.recFollowup));
    });
  }

  /* ------------------------------------------------------------------ */
  /* 3. EDITOR (الواجهة الرئيسية 3 أعمدة المطابقة لتصميم مَتْن)           */
  /* ------------------------------------------------------------------ */
  async function ensureDepotList() {
    const res = await CE.call('search_depots', { limit: 200 });
    state.depots = res.rows || [];
    if (!state.depotId && state.depots.length) {
      const withDraft = state.depots.find((d) => ['DRAFTED', 'APPROVED', 'INDEXED', 'EXPORTED'].includes(d.state));
      state.depotId = (withDraft || state.depots[0]).id;
    }
  }

  async function renderEditor(root) {
    await ensureDepotList();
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
      root.querySelector('#emptyNewBtn').onclick = () => openNewDepotModal();
      root.querySelector('#emptyIdentityBtn').onclick = () => navigate('settings');
      root.querySelector('#emptyLoadDemoBtn').onclick = async () => {
        try {
          const res = await CE.call('load_demo_data');
          state.depotId = res.depot_id;
          toast('تم تحميل ملف تجريبي للمعاينة');
          await renderEditor(root);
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

    // Render beloved 3-column Matn desk with FULL feature parity!
    root.innerHTML = `
      <div class="ce-file-strip">
        <div class="ce-file-meta">
          <select id="activeDepotSel" aria-label="اختر ملف العقد">
            ${state.depots.map((d) => `<option value="${d.id}" ${d.id === state.depotId ? 'selected' : ''}>#${d.ref_no} — ${esc(d.party1)}${d.party2 ? ' × ' + esc(d.party2) : ''}</option>`).join('')}
          </select>
          <span class="ce-tag ${stateTagClass(depot.state)}">${esc(detail.state_label)}</span>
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
        <!-- RIGHT RAIL: فهرس البنود وأدوات المستند الكاملة -->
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

        <!-- CENTER WORKSPACE: ورقة العقد / محرر Markdown / دورة الحياة -->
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
              ${renderEditorCenter(detail, excluded, varValueMap, isFrozen, clauseMeta)}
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

        <!-- LEFT RAIL: بيانات العقد والمتغيرات والتدقيق -->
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

    bindEditorEvents(root, detail, isFrozen);
  }

  function renderEditorCenter(detail, excluded, varValueMap, isFrozen, clauseMeta) {
    const depot = detail.depot;
    const acte = detail.acte;
    const draft = detail.draft;
    const clauses = detail.clauses || [];
    const meta = clauseMeta || {};

    if (state.editorMode === 'lifecycle') {
      return renderLifecycleWorkspace(detail);
    }

    const refBadge = acte
      ? `فهرس: ${esc(acte.repertoire)}`
      : `إيداع #${esc(depot.ref_no)}/${esc(depot.year)} (قبل الفهرسة)`;

    if (!draft) {
      return `
        <div class="paper" style="min-height:auto;zoom:${state.zoom};">
          <div class="paperTitle">بدء صياغة المسوّدة</div>
          <div class="ornament">◆</div>
          <p class="explain" style="text-align:center;">
            الملف <strong>#${depot.ref_no}</strong> (${esc(depot.party1)}${depot.party2 ? ' × ' + esc(depot.party2) : ''}).
            اختر <strong>نموذج عقد</strong> جاهز أو ابدأ مسوّدة فارغة مباشرة بصيغة <code># بند</code> و<code>[اسم المتغير]</code> — لا تُشترط الفهرسة المسبقة للتحرير.
          </p>
          ${detail.missing_documents.length ? `<div class="notice" style="margin-top:14px;">حالة الوثائق (مؤشر معلوماتي): <strong>${esc((detail.docs_completeness && detail.docs_completeness.label) || 'لا توجد وثائق مرفقة')}</strong> — رفع الوثائق اختياري، ويمكنك بدء التحرير فورًا وإضافة المرفقات في أي وقت.</div>` : ''}
          <div class="cardgrid" style="margin-top:18px;">
            ${(detail.modeles || []).map((m) => `
              <button class="tpl" type="button" data-start-modele="${m.id}">
                <span class="badgeIcon">${ic('doc', 19)}</span>
                <span><strong>${esc(m.label)}</strong><small>${esc(m.type_label || 'نموذج عقد')} · ${m.clause_count || 0} بند · ${m.variable_count || 0} متغير</small></span>
              </button>
            `).join('')}
            <button class="tpl" type="button" data-start-blank="1">
              <span class="badgeIcon">${ic('plus', 19)}</span>
              <span><strong>مسوّدة جديدة فارغة</strong><small>ابدأ كتابة البنود والمتغيرات مباشرة</small></span>
            </button>
          </div>
          <div class="inline" style="gap:8px;justify-content:center;margin-top:14px;flex-wrap:wrap;">
            <button class="btn outline small" type="button" id="goModelsFromStart">${ic('list', 14)}<span>إدارة نماذج العقود</span></button>
            <button class="btn outline small" type="button" id="goLifecycleFromPaper">${ic('folder', 14)}<span>إدارة الوثائق والمراحل</span></button>
          </div>
        </div>
      `;
    }

    if (state.editorMode === 'markdown') {
      return `
        <div class="paper" style="zoom:${state.zoom};">
          ${
            isFrozen
              ? `<div class="ce-frozen-banner"><span><strong>المسوّدة مقفولة بعد الاعتماد</strong> (الإصدار R${draft.revision_no}) — لا يُسمح بتعديلها إلا بفتح إصدار جديد بسبب مكتوب.</span><button class="btn outline small" type="button" id="bannerNewRev">فتح مراجعة جديدة</button></div>`
              : ''
          }
          <div class="paper-head">
            <span class="docmark">تحرير المصدر النصّي (Markdown × المحرك)</span>
            <span class="ref">${refBadge} · R${draft.revision_no || 1}</span>
          </div>
          <p class="muted" style="margin:10px 0 12px;">استخدم <code># عنوان البند</code> لفتح بند جديد و<code>[اسم المتغير]</code> لإدراج حقل تفاعلي موحّد.</p>
          <textarea class="ce-md-area" id="mdEditor" ${isFrozen ? 'readonly' : ''}>${esc(state.draftMd)}</textarea>
          <section class="notice" style="margin-top:14px;">
            <strong>معاينة نص البنود المباشرة</strong>
            <p class="muted">تظهر القيم والحروف هنا أثناء التحرير، دون تغيير النص الأصلي أو حفظ قيمة منفصلة. التنسيق النهائي في نسخة Word.</p>
            <div id="mdLivePreview" aria-live="polite" style="white-space:pre-wrap;overflow-wrap:anywhere;">جارٍ إعداد المعاينة…</div>
          </section>
          ${(detail.warnings || []).length ? `<div class="notice warm" style="margin-top:12px;">${detail.warnings.map((w) => `<div>• ${esc(w)}</div>`).join('')}</div>` : ''}
        </div>
      `;
    }

    // Default: Matn beloved calm paper sheet!
    return `
      <article id="paper" class="paper" style="zoom:${state.zoom};" aria-label="ورقة العقد">
        ${
          isFrozen
            ? `<div class="ce-frozen-banner"><span><strong>نسخة معتمدة ومجمّدة</strong> — رقم الإشهاد: <bdi dir="ltr">${esc((detail.attestation && detail.attestation.number) || '')}</bdi>${depot.is_indexed ? '' : ' · بانتظار الفهرسة'}</span><button class="btn outline small" type="button" id="bannerNewRev">فتح مراجعة جديدة</button></div>`
            : ''
        }
        <div class="paper-head">
          <span class="docmark">${esc((detail.type && detail.type.label_ar) || 'عقد موثق')}</span>
          <span class="ref">${refBadge} · R${draft.revision_no || 1}</span>
        </div>
        <h1 class="paperTitle">${esc((detail.type && detail.type.label_ar) || 'مسودة عقد')}</h1>
        <div class="ornament">◆</div>
        ${
          clauses.length
            ? clauses.map((c) => {
                const bodyHtml = renderClauseBodyWithChips(c.body, varValueMap);
                const align = (meta[String(c.position)] && meta[String(c.position)].align) || 'right';
                return `
                  <section class="clause ${state.activeClausePos === c.position ? 'active' : ''} ${excluded.has(c.position) ? 'excluded' : ''}" id="clause-${c.position}">
                    <div class="heading">
                      <span class="prefix">البند ${c.position + 1}</span>
                      <span class="punct">—</span>
                      <span class="hText">${esc(c.title)}</span>
                      ${!isFrozen ? `<button class="clause-mini-btn" type="button" data-edit-clause="${c.position}" title="تحرير البند" style="opacity:0.6;">${ic('pen', 13)}</button>` : ''}
                    </div>
                    <div class="bodyText ${!isFrozen ? 'clause-body-editable' : ''}" style="text-align:${esc(align)};">${bodyHtml}</div>
                  </section>
                `;
              }).join('')
            : `<div class="ce-empty">لا توجد بنود بعد. استخدم زر «+ إضافة بند» أو انتقل إلى «تحرير النص».</div>`
        }
        <div class="tail">
          ${detail.attestation ? `مُعتمد ببصمة SHA-256: <bdi dir="ltr">${esc(String(detail.attestation.docx_sha || '').slice(0, 20))}…</bdi>` : 'الديباجة والإطار والخاتمة الرسمية تُضاف حرفيًا من قالب Word المعتمد في محرك Python.'}
        </div>
      </article>
    `;
  }

  // Every tafqeet filter in a contract body is rendered by Python as words + digits.
  // The UI only asks the engine (`tafqeet`) — it never re-implements the wording.
  function tafqeetKindForFilter(filter) {
    const name = String(filter || '').split('=')[0].trim();
    if (['letters', 'amount_letters', 'amount_words_with_digits'].includes(name)) return 'amount';
    if (['date_ar', 'date_letters', 'date_words_with_digits'].includes(name)) return 'date';
    if (name === 'year_letters') return 'year';
    if (['area', 'area_letters', 'area_words_with_digits'].includes(name)) return 'area';
    if (['number_letters', 'number_words_with_digits'].includes(name)) return 'number';
    return '';
  }
  const TAFQEET_FILTERS = ['amount_letters', 'amount_words_with_digits', 'area_letters', 'area_words_with_digits',
    'date_letters', 'date_words_with_digits', 'year_letters', 'number_letters', 'number_words_with_digits'];

  function renderClauseBodyWithChips(body, varValueMap) {
    // Safe escaping + **bold** + interactive [variable] chips matching Matn's signature style
    const re = /(\[[^\[\]\n]{1,60}\]|\*\*[^*\n]+\*\*)/g;
    let out = '';
    let last = 0;
    let m;
    while ((m = re.exec(body)) !== null) {
      out += esc(body.slice(last, m.index));
      const token = m[1];
      if (token.startsWith('**') && token.endsWith('**')) {
        out += `<strong>${esc(token.slice(2, -2))}</strong>`;
      } else {
        const rawName = token.slice(1, -1).trim();
        if (rawName.startsWith('وسم:')) {
          out += `<span class="chip refchip">${esc(rawName)}</span>`;
        } else {
          const [name, ...filterParts] = rawName.split('|').map((x) => x.trim());
          const filter = (filterParts[0] || '').split('=')[0].trim();
          const val = String(varValueMap[name] || '').trim();
          const cls = val ? 'chip' : 'chip blank';
          const filterKind = tafqeetKindForFilter(filter);
          out += `<button type="button" class="${cls}" data-chip-var="${esc(name)}" ${filterKind ? `data-amount-chip="${esc(name)}" data-amount-filter="${esc(rawName)}" data-tafqeet-kind="${filterKind}"` : ''} title="${esc(rawName)}">${esc(filterKind && val ? 'جارٍ التفقيط…' : (val || rawName))}</button>`;
        }
      }
      last = re.lastIndex;
    }
    out += esc(body.slice(last));
    return out;
  }

  function renderLifecycleWorkspace(detail) {
    const depot = detail.depot;
    const draft = detail.draft;
    const states = state.meta.states;
    const currentIdx = states.findIndex((s) => s.key === depot.state);
    const docs = detail.documents || [];
    const files = detail.files || [];
    const regs = (detail.integrations || []).filter((i) => i.kind === 'registration');
    const pubs = (detail.integrations || []).filter((i) => i.kind === 'publication');
    const deliveries = detail.deliveries || [];
    const archives = detail.archives || [];
    const wc = detail.working_copy || {};
    const signing = detail.signing || {};
    const signingDates = signing.dates || detail.signing_dates || [];
    const isFrozen = !!(draft && draft.frozen);
    const canExportOfficial = !!(detail.attestation && depot.is_approved && depot.is_indexed);

    return `
      <div style="max-width:960px;margin:0 auto;">
        <div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('listCheck', 18)}<span>مسار دورة الحياة (${states.length} مراحل محروسة)</span></h2>
            <div class="inline" style="gap:6px;">
              <span class="ce-tag ${depot.is_approved ? 'ok' : ''}">${depot.is_approved ? 'معتمد' : 'غير معتمد'}</span>
              <span class="ce-tag ${depot.is_indexed ? 'ok' : 'gold'}">${depot.is_indexed ? 'مفهرس' : 'غير مفهرس'}</span>
              <span class="ce-tag ${stateTagClass(depot.state)}">${esc(detail.state_label)}</span>
            </div>
          </div>
          <div class="ce-steps">
            ${states.map((s, idx) => `
              <div class="ce-step ${idx < currentIdx ? 'done' : idx === currentIdx ? 'current' : ''}">
                <span class="idx">${idx < currentIdx ? '✓' : idx + 1}</span>
                <span>${esc(s.label)}</span>
              </div>
            `).join('')}
          </div>
          ${(detail.transitions || []).map((t) => `
            <div class="ce-doc-row">
              <div>
                <strong>${esc(t.label)}</strong>
                <div class="muted">${t.ok ? 'البوابة مستوفية وجاهزة للانتقال.' : t.reasons.map(esc).join(' · ')}</div>
              </div>
              <button class="btn ${t.ok ? 'primary' : 'outline'} small" type="button" data-advance-target="${esc(t.target)}" ${t.target === 'APPROVED' ? 'data-is-approve="1"' : ''} ${t.target === 'INDEXED' ? 'data-is-index="1"' : ''}>
                ${t.target === 'APPROVED' ? 'اعتماد النسخة الموقّعة' : t.target === 'INDEXED' ? 'فهرسة العقد' : 'تنفيذ الانتقال'}
              </button>
            </div>
          `).join('')}
        </div>

        <div class="ce-grid-2" style="margin-bottom:14px;">
          <div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('download', 18)}<span>نسخة العمل للمراجعة (قبل الاعتماد)</span></h2>
              <span class="ce-tag ${wc.up_to_date ? 'ok' : wc.downloaded ? 'bad' : 'warn'}">${wc.up_to_date ? 'مطابقة للمسوّدة' : wc.downloaded ? 'منتهية بعد التعديل' : 'غير محمّلة'}</span>
            </div>
            <p class="explain">تُستخرج من قالب أصل العقد بصيغة Word لتُراجع وتُوقَّع دون تجميد المسوّدة أو فهرستها مسبقًا. أي تعديل بعد التحميل يُلزم إعادة التحميل قبل الاعتماد.</p>
            ${
              wc.downloaded
                ? `<div class="notice" style="margin-top:10px;">
                    <div>بصمة نسخة العمل المحمّلة: <span class="mono">${esc(String(wc.downloaded_fingerprint || '').slice(0, 20))}…</span></div>
                    <div>البصمة الحالية للمسوّدة: <span class="mono">${esc(String(wc.current_fingerprint || '').slice(0, 20))}…</span></div>
                    ${wc.working_copy_at ? `<div class="muted">آخر تحميل: ${shortDate(wc.working_copy_at)}</div>` : ''}
                  </div>`
                : `<div class="notice warm" style="margin-top:10px;">لم تُحمَّل نسخة العمل للمراجعة بعد.</div>`
            }
            ${
              draft && !isFrozen
                ? `<div style="margin-top:12px;"><button class="btn primary small" type="button" id="lcWorkingCopyBtn">${ic('download', 15)}<span>تحميل أصل العقد (نسخة العمل DOCX)</span></button></div>`
                : ''
            }
          </div>

          <div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('date', 18)}<span>تواريخ الإمضاء المرتبة</span></h2>
              <span class="ce-tag ${signing.date ? 'ok' : 'warn'}">${signing.date ? esc(signing.date) : 'غير محدد'}</span>
            </div>
            <p class="explain">القاعدة النشطة: <strong>${esc(signing.rule_label || 'آخر تاريخ إمضاء')}</strong>${signing.override_rule ? ' (مخصّص لهذا الملف)' : ' (افتراضي المكتب)'}.</p>
            ${
              signingDates.length
                ? signingDates.map((sd) => `
                    <div class="ce-doc-row">
                      <div>
                        <strong>${sd.seq}. ${esc(sd.signed_at)}</strong>
                        ${sd.party_label ? ` — ${esc(sd.party_label)}` : ''}
                        ${sd.note ? `<div class="muted">${esc(sd.note)}</div>` : ''}
                      </div>
                      ${sd.is_designated ? '<span class="ce-tag ok">معيّن</span>' : ''}
                    </div>
                  `).join('')
                : `<div class="muted">لا توجد تواريخ إمضاء مسجّلة بعد.</div>`
            }
            ${
              !isFrozen
                ? `<div style="margin-top:12px;"><button class="btn outline small" type="button" id="lcSigningDatesBtn">${ic('date', 15)}<span>ترتيب وتعديل تواريخ الإمضاء</span></button></div>`
                : ''
            }
          </div>
        </div>

        <div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('folder', 18)}<span>ملف الوثائق والمرفقات (اختياري)</span></h2>
            <div class="inline" style="gap:8px;">
              ${(() => {
                const dc = detail.docs_completeness || {};
                const dcCls = dc.status === 'user_confirmed' ? 'ok' : dc.status === 'has_attachments' ? 'gold' : '';
                return `<span class="ce-tag ${dcCls}" id="docsCompletenessTag">${esc(dc.label || 'لا توجد وثائق مرفقة')}</span>
                        <button class="btn outline small" type="button" id="btnToggleDocsComplete">${dc.user_confirmed ? 'إلغاء تأكيد الاكتمال' : 'تأكيد اكتمال الملف'}</button>`;
              })()}
            </div>
          </div>
          <p class="explain" style="margin-bottom:10px;">رفع الوثائق اختياري ولا يمنع بدء التحرير أو الاعتماد أو الفهرسة؛ يمكنك إضافة مرفق واحد أو عدة مرفقات في أي وقت.</p>
          ${
            docs.length
              ? docs.map((d) => `
                  <div class="ce-doc-row">
                    <div>
                      <strong>${esc(d.label)}</strong>
                      <div class="muted">${d.stored_uuid ? `مرفق: ${esc(d.original_name)} (${fmtBytes(d.bytes)})` : 'بلا مرفق حاليًا (اختياري)'}</div>
                    </div>
                    <div class="inline" style="gap:6px;">
                      <span class="ce-tag ${d.stored_uuid ? 'ok' : ''}">${d.stored_uuid ? 'مرفق ببصمة' : 'غير مرفق'}</span>
                      <button class="btn outline small" type="button" data-attach-label="${esc(d.label)}">إرفاق ملف</button>
                      ${d.stored_uuid ? `<button class="btn outline small redText" type="button" data-detach-label="${esc(d.label)}">فصل</button>` : ''}
                    </div>
                  </div>
                `).join('')
              : `<div class="muted">لا توجد وثائق مرفقة لهذا الملف حاليًا — يمكنك البدء في التحرير مباشرة وإرفاق الوثائق لاحقًا عند الحاجة.</div>`
          }
          ${
            !depot.is_indexed
              ? `<div class="ce-doc-row" style="margin-top:12px;border-top:1px solid var(--line);padding-top:12px;">
                  <div>
                    <strong>فهرسة العقد في السجل الرسمي</strong>
                    <div class="muted">${depot.is_approved ? 'المسوّدة معتمدة وموقّعة — جاهز لتعيين رقم الفهرس وتاريخ العقد.' : 'مقفل حتى اعتماد المسوّدة وتوقيعها أولًا (قاعدة العمل: الاعتماد قبل الفهرسة).'}</div>
                  </div>
                  <button class="btn ${depot.is_approved ? 'primary' : 'outline'} small" type="button" id="lcIndexBtn" ${!depot.is_approved ? 'disabled title="اعتمد المسوّدة أولًا"' : ''}>فهرسة العقد في السجل</button>
                </div>`
              : `<div class="notice" style="margin-top:12px;">تمت فهرسة العقد برقم <bdi dir="ltr"><strong>${esc(detail.acte ? detail.acte.repertoire : '')}</strong></bdi> بتاريخ ${esc(detail.acte ? detail.acte.act_date : '')}.</div>`
          }
        </div>

        <div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('download', 18)}<span>الملفات المُولَّدة والتصدير الرسمي (Word / PDF)</span></h2>
            ${
              detail.export_templates && detail.export_templates.length && canExportOfficial
                ? `<div class="inline" style="gap:8px;">
                    <select id="lcExportTpl" style="height:34px;padding:0 10px;font-size:13px;">
                      ${detail.export_templates.map((t) => `<option value="${esc(t.key)}">${esc(t.label)}</option>`).join('')}
                    </select>
                    <button class="btn primary small" type="button" id="lcExportBtn">توليد وحفظ</button>
                  </div>`
                : `<span class="muted">${depot.is_approved ? 'فهرس العقد في السجل أولًا لفتح التصدير الرسمي.' : 'يتاح التصدير الرسمي بعد الاعتماد والفهرسة.'}</span>`
            }
          </div>
          ${
            files.length
              ? files.map((f) => `
                  <div class="ce-doc-row">
                    <div>
                      <div class="inline" style="gap:6px;">
                        <strong>${esc(f.original_name || f.doc_type)}</strong>
                        <span class="ce-tag ${f.mode === 'working' ? 'gold' : 'ok'}">${f.mode === 'working' ? 'نسخة عمل' : 'وثيقة رسمية'}</span>
                      </div>
                      <div class="muted"><span class="mono">${esc(String(f.sha256 || '').slice(0, 18))}…</span> · ${fmtBytes(f.bytes)}</div>
                    </div>
                    <div class="inline" style="gap:6px;">
                      ${!String(f.doc_type || '').endsWith('_pdf') && f.mode !== 'working' ? `<button class="btn outline small" type="button" data-export-pdf="${f.id}">PDF</button>` : ''}
                      <button class="btn outline small" type="button" data-download-file="${f.id}">${ic('download', 14)}<span>تنزيل</span></button>
                    </div>
                  </div>
                `).join('')
              : `<div class="muted">لم يُولَّد أي ملف بعد.</div>`
          }
        </div>

        <div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('link', 18)}<span>التسجيل · الشهر · التسليم · الأرشيف</span></h2>
          </div>
          <div class="ce-doc-row">
            <div><strong>التسجيل</strong><div class="muted">${regs.length ? regs.map((r) => `${esc(r.ref_no)} (${shortDate(r.ref_date)}) — ${esc(r.office_name)}`).join(' | ') : 'لم يُسجَّل بعد'}</div></div>
            ${detail.acte ? `<button class="btn outline small" type="button" id="lcRegBtn">تسجيل مرجع</button>` : ''}
          </div>
          <div class="ce-doc-row">
            <div><strong>الشهر العقاري</strong><div class="muted">${pubs.length ? pubs.map((r) => `${esc(r.ref_no)} (${shortDate(r.ref_date)}) — ${esc(r.office_name)}`).join(' | ') : 'لم يُسجَّل بعد'}</div></div>
            ${detail.acte ? `<button class="btn outline small" type="button" id="lcPubBtn">تسجيل الشهر</button>` : ''}
          </div>
          <div class="ce-doc-row">
            <div>
              <strong>التسليم ووصولات التسليم المرقّمة</strong>
              ${
                deliveries.length
                  ? deliveries.map((d) => `
                      <div class="inline" style="gap:8px;margin-top:6px;flex-wrap:wrap;">
                        <span class="muted">${esc(d.doc_kind)} ← ${esc(d.recipient)} (${shortDate(d.delivered_at)})</span>
                        <button class="btn ghost small" type="button" data-receipt-docx="${d.id}">وصل DOCX</button>
                        <button class="btn ghost small" type="button" data-receipt-pdf="${d.id}">وصل PDF</button>
                        <button class="btn ghost small" type="button" data-receipt-hist="${d.id}">الطبعات</button>
                      </div>
                    `).join('')
                  : `<div class="muted">لم يُسجَّل تسليم بعد</div>`
              }
            </div>
            ${detail.acte ? `<button class="btn outline small" type="button" id="lcDelivBtn">تسجيل تسليم</button>` : ''}
          </div>
          <div class="ce-doc-row">
            <div><strong>حزمة الأرشيف</strong><div class="muted">${archives.length ? `مؤرشف (${archives.length} حزمة)` : 'لم تُنشأ حزمة أرشيف'}</div></div>
            ${detail.acte ? `<button class="btn outline small" type="button" id="lcArchBtn">إنشاء حزمة أرشيف</button>` : ''}
          </div>
        </div>
      </div>
    `;
  }

  function bindEditorEvents(root, detail, isFrozen) {
    const bindClick = (selId, fn) => { const el = root.querySelector(selId); if (el) el.onclick = fn; };
    const sel = root.querySelector('#activeDepotSel');
    if (sel) sel.onchange = () => navigate('editor', sel.value);

    root.querySelectorAll('[data-mode]').forEach((btn) => {
      btn.onclick = () => {
        state.editorMode = btn.dataset.mode;
        renderEditor(root);
      };
    });

    root.querySelectorAll('[data-ltab]').forEach((btn) => {
      btn.onclick = () => {
        state.leftTab = btn.dataset.ltab;
        renderEditor(root);
      };
    });

    const zOut = root.querySelector('#zOut');
    const zIn = root.querySelector('#zIn');
    const zReset = root.querySelector('#zReset');
    if (zOut) zOut.onclick = () => { state.zoom = Math.max(0.75, +(state.zoom - 0.1).toFixed(2)); renderEditor(root); };
    if (zIn) zIn.onclick = () => { state.zoom = Math.min(1.4, +(state.zoom + 0.1).toFixed(2)); renderEditor(root); };
    if (zReset) zReset.onclick = () => { state.zoom = 1; renderEditor(root); };

    const searchIn = root.querySelector('#varSearchInput');
    if (searchIn) {
      searchIn.oninput = () => {
        state.varSearch = searchIn.value;
        const pos = searchIn.selectionStart;
        renderEditor(root).then(() => {
          const next = document.getElementById('varSearchInput');
          if (next) { next.focus(); next.setSelectionRange(pos, pos); }
        });
      };
    }

    // Preview uses the same Python clause resolver as DOCX, never stores derived text.
    const livePreview = root.querySelector('#mdLivePreview');
    const liveMd = root.querySelector('#mdEditor');
    let previewTimer, previewSequence = 0;
    const scheduleTextPreview = () => {
      if (!livePreview || !liveMd) return;
      clearTimeout(previewTimer);
      const sequence = ++previewSequence;
      const values = Object.create(null);
      (detail.variables || []).forEach((v) => { values[v.name] = String(v.value || ''); });
      root.querySelectorAll('[data-var-input]').forEach((inp) => { values[inp.dataset.varInput] = inp.value; });
      const markdown = liveMd.value;
      livePreview.textContent = 'جارٍ إعداد المعاينة…';
      previewTimer = setTimeout(async () => {
        try {
          const result = await CE.call('preview_draft_text', { depot_id: state.depotId, markdown, values });
          if (sequence === previewSequence && livePreview.isConnected) livePreview.textContent = result.text || 'لا توجد بنود للمعاينة.';
        } catch (err) {
          if (sequence === previewSequence && livePreview.isConnected) livePreview.textContent = `تعذرت المعاينة: ${err.message}`;
        }
      }, 300);
    };
    if (liveMd) {
      liveMd.addEventListener('input', scheduleTextPreview);
      scheduleTextPreview();
    }
    root.querySelectorAll('[data-insert-amount-letters]').forEach((button) => {
      button.onclick = () => {
        if (!liveMd || isFrozen) return;
        const token = `[${button.dataset.insertAmountLetters}|amount_words_with_digits]`;
        liveMd.setRangeText(token, liveMd.selectionStart, liveMd.selectionEnd, 'end');
        liveMd.dispatchEvent(new Event('input', { bubbles: true }));
        liveMd.focus();
      };
    });

    // Python is the sole source for both the inline preview and filtered chips.
    root.querySelectorAll('[data-amount-preview]').forEach((preview) => {
      const inp = Array.from(root.querySelectorAll('[data-var-input]')).find((el) => el.dataset.varInput === preview.dataset.amountPreview);
      let timer, sequence = 0;
      const update = () => {
        clearTimeout(timer);
        const current = ++sequence, value = inp.value.trim();
        root.querySelectorAll('[data-amount-chip]').forEach((chip) => {
          if (chip.dataset.amountChip === inp.dataset.varInput) chip.textContent = value ? 'جارٍ التفقيط…' : inp.dataset.varInput;
        });
        if (!value) { preview.textContent = 'أدخل مبلغًا لعرض التفقيط.'; return; }
        timer = setTimeout(async () => {
          try {
            const result = await CE.call('tafqeet', { kind: 'amount', value });
            if (current !== sequence) return;
            preview.textContent = `القيمة المدخلة: ${value} — المنسقة: ${result.normalized} — بالحروف: ${result.text} (صالح)`;
            root.querySelectorAll('[data-amount-chip]').forEach((chip) => {
              if (chip.dataset.amountChip === inp.dataset.varInput) chip.textContent = result.text;
            });
          } catch (err) {
            if (current !== sequence) return;
            preview.textContent = `قيمة غير صالحة: ${err.message}`;
            root.querySelectorAll('[data-amount-chip]').forEach((chip) => {
              if (chip.dataset.amountChip === inp.dataset.varInput) chip.textContent = 'مبلغ غير صالح';
            });
          }
        }, 300);
      };
      inp.addEventListener('input', update);
      update();
    });
    // A filter may be visible while its input is hidden by search or another tab,
    // or while a legacy variable is typed as text. Render those chips too.
    const visibleAmountInputs = new Set(Array.from(root.querySelectorAll('[data-amount-preview]'), (el) => el.dataset.amountPreview));
    const hiddenAmountNames = new Set(Array.from(root.querySelectorAll('[data-amount-chip]'), (el) => el.dataset.amountChip));
    hiddenAmountNames.forEach(async (name) => {
      if (visibleAmountInputs.has(name)) return;
      const input = Array.from(root.querySelectorAll('[data-var-input]')).find((el) => el.dataset.varInput === name);
      const saved = (detail.variables || []).find((v) => v.name === name);
      const value = String(input ? input.value : (saved && saved.value) || '').trim();
      if (!value) return;
      const chips = Array.from(root.querySelectorAll('[data-amount-chip]')).filter((chip) => chip.dataset.amountChip === name);
      const kinds = new Set(chips.map((chip) => chip.dataset.tafqeetKind || 'amount'));
      const texts = new Map();
      for (const kind of kinds) {
        try {
          const result = await CE.call('tafqeet', { kind, value });
          texts.set(kind, result.text);
        } catch (_err) {
          texts.set(kind, null);
        }
      }
      if (input && input.value.trim() !== value) return;
      chips.forEach((chip) => {
        if (!chip.isConnected) return;
        chip.textContent = texts.get(chip.dataset.tafqeetKind || 'amount') || 'قيمة غير صالحة';
      });
    });
    root.querySelectorAll('[data-area-preview]').forEach((preview) => {
      const inp = Array.from(root.querySelectorAll('[data-var-input]')).find((el) => el.dataset.varInput === preview.dataset.areaPreview);
      let timer, sequence = 0;
      const update = () => {
        clearTimeout(timer);
        const current = ++sequence, value = inp.value.trim();
        if (!value) { preview.textContent = 'أدخل المساحة بالمتر المربع لعرض التفقيط.'; return; }
        preview.textContent = 'جارٍ التفقيط…';
        timer = setTimeout(async () => {
          try {
            const result = await CE.call('tafqeet', { kind: 'area', value });
            if (current === sequence) preview.textContent = `بالحروف والأرقام: ${result.text}`;
          } catch (err) {
            if (current === sequence) preview.textContent = `قيمة غير صالحة: ${err.message}`;
          }
        }, 300);
      };
      inp.addEventListener('input', update);
      update();
    });
    // Variable inputs -> save directly to Python Engine
    root.querySelectorAll('[data-var-input]').forEach((inp) => {
      let legacyTimer, legacySequence = 0;
      inp.addEventListener('input', () => {
        const name = inp.dataset.varInput;
        if (!visibleAmountInputs.has(name) && hiddenAmountNames.has(name)) {
          clearTimeout(legacyTimer);
          const sequence = ++legacySequence, value = inp.value.trim();
          const chips = Array.from(root.querySelectorAll('[data-amount-chip]')).filter((chip) => chip.dataset.amountChip === name);
          chips.forEach((chip) => { chip.textContent = value ? 'جارٍ التفقيط…' : name; });
          if (value) legacyTimer = setTimeout(async () => {
            const kinds = new Set(chips.map((chip) => chip.dataset.tafqeetKind || 'amount'));
            const texts = new Map();
            for (const kind of kinds) {
              try {
                const result = await CE.call('tafqeet', { kind, value });
                texts.set(kind, result.text);
              } catch (_err) {
                texts.set(kind, null);
              }
            }
            if (sequence !== legacySequence) return;
            chips.forEach((chip) => {
              if (!chip.isConnected) return;
              const text = texts.get(chip.dataset.tafqeetKind || 'amount');
              chip.textContent = text || 'قيمة غير صالحة';
            });
          }, 300);
        }
        root.querySelectorAll('[data-chip-var]').forEach((chip) => {
          if (chip.dataset.chipVar !== name || chip.dataset.amountChip) return;
          chip.textContent = inp.value.trim() || name;
          chip.classList.toggle('blank', !inp.value.trim());
        });
        scheduleTextPreview();
      });
      inp.onchange = async () => {
        const name = inp.dataset.varInput;
        try {
          await CE.call('set_variable', { depot_id: state.depotId, name, value: inp.value });
          toast(`تم حفظ المتغير «${name}»`);
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-vtype-for]').forEach((selEl) => {
      selEl.onchange = async () => {
        const name = selEl.dataset.vtypeFor;
        const current = (detail.variables || []).find((v) => v.name === name);
        try {
          await CE.call('set_variable', {
            depot_id: state.depotId,
            name,
            value: current ? current.value : '',
            vtype: selEl.value,
          });
          toast(`تم تحديث نوع «${name}»`);
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    // Clicking a chip in the paper focuses its left-rail variable input
    root.querySelectorAll('[data-chip-var]').forEach((chip) => {
      chip.onclick = () => {
        state.leftTab = 'vars';
        state.varSearch = '';
        renderEditor(root).then(() => {
          const target = root.querySelector(`[data-var-input="${CSS.escape(chip.dataset.chipVar)}"]`);
          if (target) { target.scrollIntoView({ block: 'center', behavior: 'smooth' }); target.focus(); target.select(); }
        });
      };
    });

    // Clause TOC navigation & exclusion toggle
    root.querySelectorAll('[data-goto-clause]').forEach((btn) => {
      btn.onclick = () => {
        state.activeClausePos = Number(btn.dataset.gotoClause);
        state.editorMode = 'paper';
        renderEditor(root).then(() => {
          const el = document.getElementById(`clause-${state.activeClausePos}`);
          if (el) el.scrollIntoView({ block: 'start', behavior: 'smooth' });
        });
      };
    });

    root.querySelectorAll('[data-toggle-clause]').forEach((btn) => {
      btn.onclick = async () => {
        const pos = Number(btn.dataset.toggleClause);
        const nextSet = new Set(detail.excluded || []);
        if (nextSet.has(pos)) nextSet.delete(pos);
        else nextSet.add(pos);
        try {
          await CE.call('set_exclusions', { depot_id: state.depotId, positions: Array.from(nextSet) });
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    // Markdown editor
    const mdArea = root.querySelector('#mdEditor');
    if (mdArea && !isFrozen) {
      mdArea.oninput = () => {
        state.draftMd = mdArea.value;
        state.dirtyMd = true;
        const btn = root.querySelector('#btnSaveDraft span');
        if (btn) btn.textContent = 'حفظ التعديلات *';
      };
    }

    const insClause = root.querySelector('#btnInsertClause');
    if (insClause && mdArea) {
      insClause.onclick = () => {
        const snippet = '\n\n# عنوان البند الجديد\nنص البند مع [اسم المتغير].';
        mdArea.value += snippet;
        state.draftMd = mdArea.value;
        state.dirtyMd = true;
        mdArea.dispatchEvent(new Event('input', { bubbles: true }));
        mdArea.focus();
      };
    }

    const insVar = root.querySelector('#btnInsertVar');
    if (insVar) {
      insVar.onclick = () => {
        if (mdArea && !isFrozen) {
          const start = mdArea.selectionStart || mdArea.value.length;
          const end = mdArea.selectionEnd || start;
          const tok = '[اسم المتغير]';
          mdArea.value = mdArea.value.slice(0, start) + tok + mdArea.value.slice(end);
          state.draftMd = mdArea.value;
          state.dirtyMd = true;
          mdArea.focus();
          mdArea.setSelectionRange(start + 1, start + tok.length - 1);
          mdArea.dispatchEvent(new Event('input', { bubbles: true }));
          return;
        }
        // In paper mode, open quick insert variable dialog
        const vars = detail.variables || [];
        const clauses = detail.clauses || [];
        if (!clauses.length) return;
        openModal({
          title: 'إدراج متغير في البند النشط',
          icon: 'braces',
          bodyHtml: `
            <form id="insVarForm">
              <label class="formlabel">اسم المتغير<input name="name" list="existingVarsList" required placeholder="مثال: رقم القطعة" /></label>
              <datalist id="existingVarsList">${vars.map((v) => `<option value="${esc(v.name)}"></option>`).join('')}</datalist>
            </form>
          `,
          footHtml: `<button class="btn primary" type="submit" form="insVarForm">إدراج في البند ${(state.activeClausePos || 0) + 1}</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { setError, close }) {
            content.querySelector('#insVarForm').onsubmit = async (ev) => {
              ev.preventDefault();
              const name = String(new FormData(ev.currentTarget).get('name') || '').trim();
              if (!name) return;
              const cl = clauses[state.activeClausePos || 0] || clauses[0];
              try {
                await CE.call('clause_update', {
                  depot_id: state.depotId,
                  pos: cl.position,
                  body: `${cl.body} [${name}]`.trim(),
                });
                state.dirtyMd = false;
                toast(`تم إدراج [${name}] في البند`);
                close();
                await renderEditor(root);
              } catch (err) {
                setError(err.message);
              }
            };
          },
        });
      };
    }

    const tbUndo = root.querySelector('#tbUndo');
    if (tbUndo) {
      tbUndo.onclick = async () => {
        const snaps = detail.snapshots || [];
        if (snaps.length < 2) return;
        try {
          await CE.call('restore_snapshot', { depot_id: state.depotId, revision: snaps[1].revision });
          state.dirtyMd = false;
          toast('تم التراجع باستعادة اللقطة السابقة كإصدار جديد');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const tbBold = root.querySelector('#tbBold');
    if (tbBold) {
      tbBold.onclick = () => {
        if (mdArea && !isFrozen) {
          const s = mdArea.selectionStart || 0;
          const e = mdArea.selectionEnd || s;
          const selText = mdArea.value.slice(s, e) || 'نص عريض';
          mdArea.value = mdArea.value.slice(0, s) + `**${selText}**` + mdArea.value.slice(e);
          state.draftMd = mdArea.value;
          state.dirtyMd = true;
          mdArea.focus();
        } else {
          toast('انتقل إلى «تحرير النص» لتنسيق نص عريض **...**');
        }
      };
    }

    const tbAlign = root.querySelector('#tbAlign');
    if (tbAlign) {
      tbAlign.onclick = async () => {
        const pos = state.activeClausePos || 0;
        const cur = ((detail.clause_meta || {})[String(pos)] || {}).align || 'right';
        const nextIdx = (state.alignOptions.indexOf(cur) + 1) % state.alignOptions.length;
        const nextAlign = state.alignOptions[nextIdx];
        try {
          await CE.call('clause_set_meta', { depot_id: state.depotId, pos, align: nextAlign });
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const btnPrintA4 = root.querySelector('#btnPrintA4');
    if (btnPrintA4) btnPrintA4.onclick = () => window.print();

    const btnAddClause = root.querySelector('#btnAddClause');
    if (btnAddClause) btnAddClause.onclick = () => features.openClauseModal(null, null);

    const btnAddField = root.querySelector('#btnAddField');
    if (btnAddField && insVar) btnAddField.onclick = () => insVar.click();

    root.querySelectorAll('[data-edit-clause]').forEach((btn) => {
      btn.onclick = () => {
        const pos = Number(btn.dataset.editClause);
        const cl = (detail.clauses || []).find((c) => c.position === pos);
        if (cl) features.openClauseModal(pos, cl);
      };
    });

    root.querySelectorAll('[data-clause-menu]').forEach((btn) => {
      btn.onclick = () => {
        const pos = Number(btn.dataset.clauseMenu);
        const cl = (detail.clauses || []).find((c) => c.position === pos);
        if (!cl) return;
        const excludedSet = new Set(detail.manual_excluded || []);
        openModal({
          title: `خيارات البند ${pos + 1}: ${cl.title}`,
          icon: 'more',
          bodyHtml: `
            <div class="stack">
              <button class="rowitem" type="button" data-cm="edit">${ic('pen', 16)}<span class="itemText"><b>تحرير البند</b></span></button>
              <button class="rowitem" type="button" data-cm="dup">${ic('copy', 16)}<span class="itemText"><b>تكرار البند</b></span></button>
              <button class="rowitem" type="button" data-cm="rule">${ic('settings', 16)}<span class="itemText"><b>قاعدة إظهار/إخفاء شرطية</b></span></button>
              <button class="rowitem" type="button" data-cm="toggle">${ic('eye', 16)}<span class="itemText"><b>${excludedSet.has(pos) ? 'إعادة تضمين البند في Word' : 'استثناء البند من Word'}</b></span></button>
              <button class="rowitem" type="button" data-cm="up" ${pos === 0 ? 'disabled' : ''}>${ic('arrowUp', 16)}<span class="itemText"><b>تحريك لأعلى</b></span></button>
              <button class="rowitem" type="button" data-cm="down" ${pos >= (detail.clauses || []).length - 1 ? 'disabled' : ''}>${ic('arrowDown', 16)}<span class="itemText"><b>تحريك لأسفل</b></span></button>
              <button class="rowitem" type="button" data-cm="del" style="color:var(--red);">${ic('trash', 16)}<span class="itemText"><b>حذف البند</b></span></button>
            </div>
          `,
          footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
          onMount(content, { setError, close }) {
            content.querySelectorAll('[data-cm]').forEach((b) => {
              b.onclick = async () => {
                const act = b.dataset.cm;
                try {
                  if (act === 'edit') { close(); features.openClauseModal(pos, cl); return; }
                  if (act === 'rule') { close(); features.openClauseRuleModal(pos, cl); return; }
                  if (act === 'dup') await CE.call('clause_duplicate', { depot_id: state.depotId, pos });
                  if (act === 'up') await CE.call('clause_move', { depot_id: state.depotId, from_pos: pos, to_pos: Math.max(0, pos - 1) });
                  if (act === 'down') await CE.call('clause_move', { depot_id: state.depotId, from_pos: pos, to_pos: Math.min(detail.clauses.length - 1, pos + 1) });
                  if (act === 'toggle') {
                    if (excludedSet.has(pos)) excludedSet.delete(pos);
                    else excludedSet.add(pos);
                    await CE.call('set_exclusions', { depot_id: state.depotId, positions: Array.from(excludedSet) });
                  }
                  if (act === 'del') await CE.call('clause_delete', { depot_id: state.depotId, pos });
                  state.dirtyMd = false;
                  close();
                  await renderEditor(root);
                } catch (err) {
                  setError(err.message);
                }
              };
            });
          },
        });
      };
    });

    // Drag & drop clause reordering in TOC
    let dragFrom = null;
    root.querySelectorAll('.tocrow[draggable="true"]').forEach((row) => {
      row.ondragstart = () => { dragFrom = Number(row.dataset.dragPos); row.classList.add('dragging'); };
      row.ondragend = () => { row.classList.remove('dragging'); root.querySelectorAll('.drag-over').forEach((x) => x.classList.remove('drag-over')); };
      row.ondragover = (e) => { e.preventDefault(); row.classList.add('drag-over'); };
      row.ondragleave = () => row.classList.remove('drag-over');
      row.ondrop = async (e) => {
        e.preventDefault();
        row.classList.remove('drag-over');
        const toPos = Number(row.dataset.dragPos);
        if (dragFrom == null || dragFrom === toPos) return;
        try {
          await CE.call('clause_move', { depot_id: state.depotId, from_pos: dragFrom, to_pos: toPos });
          state.dirtyMd = false;
          toast('تم إعادة ترتيب البنود');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-var-props]').forEach((btn) => {
      btn.onclick = () => {
        const vObj = (detail.variables || []).find((v) => v.name === btn.dataset.varProps);
        if (vObj) features.openVarPropertiesModal(vObj);
      };
    });

    const saveBtn = root.querySelector('#btnSaveDraft');
    if (saveBtn) {
      saveBtn.onclick = async () => {
        try {
          await CE.call('save_draft', { depot_id: state.depotId, markdown: state.draftMd, reason: 'حفظ من المحرر' });
          state.dirtyMd = false;
          toast('تم حفظ المسوّدة وتوليد لقطة إصدار');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    // Start draft buttons
    bindClick('#goModelsFromStart', () => navigate('models'));
    root.querySelectorAll('[data-start-modele]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          await CE.call('start_draft', { depot_id: state.depotId, modele_id: Number(btn.dataset.startModele) });
          state.editorMode = 'paper';
          toast('تم إنشاء المسوّدة من النموذج');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });
    const startBlank = root.querySelector('[data-start-blank]');
    if (startBlank) {
      startBlank.onclick = async () => {
        try {
          await CE.call('start_draft', {
            depot_id: state.depotId,
            markdown: '# موضوع العقد\nتم الاتفاق بين [الطرف الأول] و[الطرف الثاني] بتاريخ [تاريخ العقد].\n\n# الثمن\nحدد الثمن الإجمالي بمبلغ [مبلغ العقد].',
          });
          state.editorMode = 'markdown';
          toast('تم إنشاء مسوّدة جديدة');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    // Working copy / Signing dates / Approve / Index / New revision / Export
    const downloadWorkingCopyHandler = async () => {
      try {
        if (state.dirtyMd) {
          await CE.call('save_draft', { depot_id: state.depotId, markdown: state.draftMd, reason: 'حفظ قبل تحميل نسخة العمل' });
          state.dirtyMd = false;
        }
        const res = await CE.call('download_working_copy', { depot_id: state.depotId, template_key: 'acte' });
        if (res.download) {
          downloadBase64(res.download.content_b64, res.download.filename, res.download.mime);
        }
        toast('تم توليد وتحميل نسخة العمل للمراجعة (دون تجميد المسوّدة)');
        await renderEditor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };
    bindClick('#btnDownloadWorkingCopy', downloadWorkingCopyHandler);
    bindClick('#railWorkingCopyBtn', downloadWorkingCopyHandler);
    bindClick('#lcWorkingCopyBtn', downloadWorkingCopyHandler);

    const openSigningDatesHandler = () => openSigningDatesModal(detail);
    bindClick('#btnSigningDates', openSigningDatesHandler);
    bindClick('#toolSigningDates', openSigningDatesHandler);
    bindClick('#railSigningDatesBtn', openSigningDatesHandler);
    bindClick('#lcSigningDatesBtn', openSigningDatesHandler);

    const indexHandler = async () => {
      try {
        await CE.call('index_acte', { depot_id: state.depotId });
        toast('تمت فهرسة العقد وتسجيله في سلسلة الترقيم');
        await renderEditor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };
    const btnIndexNow = root.querySelector('#btnIndexNow');
    if (btnIndexNow) btnIndexNow.onclick = indexHandler;
    const lcIndexBtn = root.querySelector('#lcIndexBtn');
    if (lcIndexBtn) lcIndexBtn.onclick = indexHandler;

    const goLc = root.querySelector('#goLifecycleFromPaper');
    if (goLc) goLc.onclick = () => { state.editorMode = 'lifecycle'; renderEditor(root); };

    const approveHandler = () => openApproveModal(detail);
    const approveBtn = root.querySelector('#btnApprove');
    if (approveBtn) approveBtn.onclick = approveHandler;

    const newRevHandler = () => openReasonModal('فتح مراجعة جديدة (-R)', 'سبب فتح الإصدار الجديد (مطلوب للتدقيق)', async (reason) => {
      await CE.call('open_new_revision', { depot_id: state.depotId, reason });
      toast('تم فتح إصدار جديد للمسوّدة');
      await renderEditor(root);
    });
    const newRevBtn = root.querySelector('#btnNewRev');
    if (newRevBtn) newRevBtn.onclick = newRevHandler;
    const bannerRev = root.querySelector('#bannerNewRev');
    if (bannerRev) bannerRev.onclick = newRevHandler;

    const topExport = root.querySelector('#btnExportDocx');
    if (topExport) topExport.onclick = () => openExportModal(detail);

    // Lifecycle workspace buttons
    root.querySelectorAll('[data-advance-target]').forEach((btn) => {
      btn.onclick = async () => {
        if (btn.dataset.isApprove) {
          approveHandler();
          return;
        }
        if (btn.dataset.isIndex) {
          indexHandler();
          return;
        }
        try {
          await CE.call('advance', { depot_id: state.depotId, target: btn.dataset.advanceTarget });
          toast('تم تنفيذ الانتقال بنجاح');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-attach-label]').forEach((btn) => {
      btn.onclick = () => {
        state.attachTarget = { depot_id: state.depotId, label: btn.dataset.attachLabel };
        document.getElementById('ceAttachInput').click();
      };
    });

    root.querySelectorAll('[data-detach-label]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          await CE.call('detach_document', { depot_id: state.depotId, label: btn.dataset.detachLabel });
          toast('تم فصل المرفق');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    const toggleDocsBtn = root.querySelector('#btnToggleDocsComplete');
    if (toggleDocsBtn) {
      toggleDocsBtn.onclick = async () => {
        const cur = !!(detail.docs_completeness && detail.docs_completeness.user_confirmed);
        try {
          await CE.call('set_docs_complete', { depot_id: state.depotId, complete: !cur });
          toast(!cur ? 'تم تسجيل تأكيد المستخدم لاكتمال الملف (مؤشر معلوماتي)' : 'تم إلغاء تأكيد اكتمال الملف');
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const lcExportBtn = root.querySelector('#lcExportBtn');
    if (lcExportBtn) {
      lcExportBtn.onclick = async () => {
        const tpl = root.querySelector('#lcExportTpl').value;
        try {
          const res = await CE.call('export_document', { depot_id: state.depotId, template_key: tpl });
          toast('تم توليد وحفظ الملف في الخزنة');
          const dl = await CE.call('download_file', { generated_id: res.file.id });
          downloadBase64(dl.content_b64, dl.filename, dl.mime);
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    root.querySelectorAll('[data-download-file]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const dl = await CE.call('download_file', { generated_id: Number(btn.dataset.downloadFile) });
          downloadBase64(dl.content_b64, dl.filename, dl.mime);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    const lcRegBtn = root.querySelector('#lcRegBtn');
    if (lcRegBtn) lcRegBtn.onclick = () => openIntegrationModal('registration');
    const lcPubBtn = root.querySelector('#lcPubBtn');
    if (lcPubBtn) lcPubBtn.onclick = () => openIntegrationModal('publication');
    const lcDelivBtn = root.querySelector('#lcDelivBtn');
    if (lcDelivBtn) lcDelivBtn.onclick = () => openDeliveryModal();
    const lcArchBtn = root.querySelector('#lcArchBtn');
    if (lcArchBtn) lcArchBtn.onclick = async () => {
      try {
        await CE.call('archive_package', { depot_id: state.depotId });
        toast('تم إنشاء حزمة الأرشيف وتوثيق بصمتها');
        await renderEditor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    root.querySelectorAll('[data-export-pdf]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const res = await CE.call('export_pdf', { depot_id: state.depotId, generated_id: Number(btn.dataset.exportPdf) });
          const note = res.file && res.file.note ? ` — ${res.file.note}` : '';
          toast((res.file && res.file.faithful ? 'تم تصدير PDF مطابق' : 'تم تصدير PDF بديل') + note);
          await renderEditor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    const emitReceipt = async (deliveryId, asPdf) => {
      try {
        const res = await CE.call('delivery_receipt', { depot_id: state.depotId, delivery_id: Number(deliveryId), as_pdf: !!asPdf });
        if (res.download) downloadBase64(res.download.content_b64, res.download.filename, res.download.mime);
        toast(res.receipt && res.receipt.reprint ? `تم إصدار نسخة معادة #${res.receipt.print_no}` : 'تم إصدار وصل التسليم الرسمي');
        await renderEditor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };
    root.querySelectorAll('[data-receipt-docx]').forEach((btn) => {
      btn.onclick = () => emitReceipt(btn.dataset.receiptDocx, false);
    });
    root.querySelectorAll('[data-receipt-pdf]').forEach((btn) => {
      btn.onclick = () => emitReceipt(btn.dataset.receiptPdf, true);
    });
    root.querySelectorAll('[data-receipt-hist]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const res = await CE.call('receipt_history', { depot_id: state.depotId, delivery_id: Number(btn.dataset.receiptHist) });
          const rows = res.rows || [];
          openModal({
            title: 'سجل طبعات وصل التسليم وبصماتها',
            icon: 'clock',
            bodyHtml: rows.length
              ? rows.map((r) => `<div class="ce-doc-row"><div><strong>طبعة #${r.print_no} ${r.reprint ? '(معادة)' : '(الأصل)'}</strong><div class="muted">${shortDate(r.at)} · ${fmtBytes(r.bytes)}</div></div><span class="mono">${esc(String(r.sha256 || '').slice(0, 14))}…</span></div>`).join('')
              : `<div class="muted">لم يُطبع وصل لهذا التسليم بعد.</div>`,
            footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
          });
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    // Right rail tool buttons (full parity)
    bindClick('#toolSource', () => { state.editorMode = 'markdown'; renderEditor(root); });
    bindClick('#toolParties', () => features.openPartiesModal());
    bindClick('#toolGrammar', () => features.openGrammarModal());
    bindClick('#toolLinguist', () => features.openLinguistModal());
    bindClick('#toolImportDocx', () => features.triggerDocxImport());
    bindClick('#toolClauseLib', () => features.openClauseLibraryModal());
    bindClick('#toolSaveModel', () => features.openSaveModelModal());
    bindClick('#toolGoModels', () => navigate('models'));
    bindClick('#toolBackup', () => features.openBackupModal());
    bindClick('#toolLifecycle', () => { state.editorMode = 'lifecycle'; renderEditor(root); });
    bindClick('#toolSnapshots', () => openSnapshotsModal(detail));
    bindClick('#toolRevisions', () => openRevisionsModal(detail));
    bindClick('#toolPreviewReport', () => openPreviewReportModal());
    bindClick('#toolFollowup', () => openFollowupModal(state.depotId));
    bindClick('#toolTimeline', () => openTimelineModal(detail));
    bindClick('#railBackReception', () => navigate('reception'));
    bindClick('#railHelpBtn', () => openAuthoringHelpModal());
  }

  /* ------------------------------------------------------------------ */
  /* 4. MODELS (نماذج العقود — البنود والصياغة، مستقلة عن قالب Word)     */
  /* ------------------------------------------------------------------ */
  async function renderModels(root) {
    const f = state.modelsFilter;
    const data = await CE.call('modeles_list', { query: f.query, type_label: f.type_label });
    const rows = data.rows || [];
    const actTypes = (state.meta && state.meta.act_types) || [];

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
      state.modelsFilter.query = root.querySelector('#mdlSearch').value.trim();
      state.modelsFilter.type_label = root.querySelector('#mdlTypeFilter').value;
      renderModels(root);
    };
    root.querySelector('#mdlApplyFilter').onclick = applyFilter;
    root.querySelector('#mdlTypeFilter').onchange = applyFilter;
    root.querySelector('#mdlSearch').onkeydown = (ev) => { if (ev.key === 'Enter') applyFilter(); };
    root.querySelector('#mdlGoLibrary').onclick = () => navigate('library');
    root.querySelector('#mdlNewBtn').onclick = () => features.openModelEditorModal(null, () => renderModels(root));

    root.querySelectorAll('[data-mdl-edit]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const item = await CE.call('modele_get', { modele_id: Number(btn.dataset.mdlEdit) });
          features.openModelEditorModal(item, () => renderModels(root));
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-mdl-dup]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const res = await CE.call('modele_duplicate', { modele_id: Number(btn.dataset.mdlDup) });
          state.meta.modeles = res.modeles;
          toast('تم نسخ نموذج العقد');
          await renderModels(root);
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
          state.meta.modeles = res.modeles;
          toast('تم حذف نموذج العقد');
          await renderModels(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });
  }

  /* ------------------------------------------------------------------ */
  /* 5. SETTINGS (هوية المكتب، المتابعة، القوالب المرجعية، التدقيق)       */
  /* ------------------------------------------------------------------ */
  async function renderSettings(root) {
    const [data, libData] = await Promise.all([
      CE.call('settings'),
      CE.call('library'),
    ]);
    const o = data.office || {};
    const fs = data.followup_settings || {};
    const enc = data.encryption || {};
    const audit = data.audit || {};
    const num = data.numbering || {};
    const p = (libData && libData.parity) || {};
    const libRows = (libData && libData.rows) || [];

    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner">
          <div class="ce-head">
            <div>
              <h1>الإعدادات والتدقيق</h1>
              <p>هوية المكتب الرسمية، سياسة متابعة النواقص، وسلامة سلاسل الترقيم والتدقيق</p>
            </div>
          </div>

          <div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('house', 18)}<span>هوية المكتب</span></h2>
              <span class="ce-tag ${data.identity.complete ? 'ok' : 'warn'}">${data.identity.complete ? 'مكتملة' : 'ناقصة'}</span>
            </div>
            <form id="officeForm">
              <div class="ce-form-grid">
                <label class="formlabel">الاسم بالعربية *<input name="name_ar" value="${esc(o.name_ar)}" required /></label>
                <label class="formlabel">الاسم بالفرنسية<input name="name_fr" value="${esc(o.name_fr)}" dir="ltr" /></label>
                <label class="formlabel">العنوان بالعربية *<input name="addr_ar" value="${esc(o.addr_ar)}" required /></label>
                <label class="formlabel">العنوان بالفرنسية<input name="addr_fr" value="${esc(o.addr_fr)}" dir="ltr" /></label>
                <label class="formlabel">الولاية *<input name="wilaya" value="${esc(o.wilaya)}" required /></label>
                <label class="formlabel">البلدية<input name="baladia" value="${esc(o.baladia)}" /></label>
                <label class="formlabel">مكتب التسجيل<input name="tasjil_office" value="${esc(o.tasjil_office)}" /></label>
                <label class="formlabel">الهاتف<input name="tel" value="${esc(o.tel)}" dir="ltr" /></label>
                <label class="formlabel">الفاكس<input name="fax" value="${esc(o.fax)}" dir="ltr" /></label>
                <label class="formlabel">البريد الإلكتروني<input name="mail" value="${esc(o.mail)}" dir="ltr" /></label>
              </div>
              <div style="margin-top:16px;"><button class="btn primary" type="submit">${ic('save', 15)}<span>حفظ هوية المكتب</span></button></div>
            </form>
          </div>

          <div class="ce-grid-2" style="margin-top:14px;">
            <div class="ce-card">
              <div class="ce-card-head">
                <h2>${ic('clock', 18)}<span>سياسة متابعة النواقص وتواريخ الإمضاء</span></h2>
              </div>
              <form id="followupSetForm">
                <label class="formlabel">حدّ التأخر (أيام)<input type="number" min="1" max="365" name="stale_days" value="${esc(fs.stale_days)}" /></label>
                <label class="formlabel">مهلة التذكير (أيام)<input type="number" min="1" max="365" name="reminder_days" value="${esc(fs.reminder_days)}" /></label>
                <label class="formlabel">القناة الافتراضية<input name="channel" value="${esc(fs.channel)}" /></label>
                <button class="btn outline" type="submit">حفظ سياسة المتابعة</button>
              </form>
              <hr />
              <form id="signingRuleDefaultForm">
                <label class="formlabel">قاعدة تاريخ الإمضاء الافتراضية للعقود متعددة التوقيع
                  <select name="rule">
                    ${((state.meta && state.meta.signing_rules) || [
                      { key: 'last', label: 'آخر تاريخ إمضاء' },
                      { key: 'first', label: 'أول تاريخ إمضاء' },
                      { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
                    ]).map((r) => `<option value="${esc(r.key)}" ${(data.signing_date_rule || 'last') === r.key ? 'selected' : ''}>${esc(r.label)}</option>`).join('')}
                  </select>
                </label>
                <button class="btn outline" type="submit">حفظ قاعدة الإمضاء</button>
              </form>
            </div>

            ${enc.configured && !data.auto_managed ? `<div class="ce-card">
              <div class="ce-card-head">
                <h2>${ic('scales', 18)}<span>الوصول إلى البيانات المشفّرة سابقًا</span></h2>
                <span class="ce-tag ${!enc.unlocked ? 'warn' : 'ok'}">${!enc.unlocked ? 'مقفول بعبارة مرور' : 'مفتوح'}</span>
              </div>
              <p class="muted" style="font-size:12.5px;margin-bottom:10px;">برنامج مخصّص لمستخدم واحد على حاسوب واحد — لا توجد حسابات متعددة أو أدوار.</p>
              <form id="idleLockForm" class="inline" style="gap:8px;margin-bottom:12px;">
                <label class="formlabel" style="margin:0;flex:1;">القفل التلقائي عند عدم الاستخدام (دقائق، 0 = معطّل)
                  <input type="number" min="0" max="240" name="minutes" value="${esc(data.idle_lock_minutes || 0)}" />
                </label>
                <button class="btn outline small" type="submit" style="align-self:flex-end;">حفظ</button>
              </form>
              <div class="inline" style="gap:8px;flex-wrap:wrap;">
                ${!enc.unlocked
                    ? `<button class="btn primary small" type="button" id="secUnlockEncBtn">فتح الخزنة بعبارة المرور</button>`
                    : `<button class="btn outline small" type="button" id="secLockEncBtn">قفل الآن</button>
                       <button class="btn outline small" type="button" id="secRotateEncBtn">تغيير عبارة المرور</button>`
                }
              </div>
              <div class="notice" style="margin-top:12px;">هذه البيانات كانت مشفّرة مسبقًا؛ احتفظ بعبارة المرور لفتحها واستعادة نسخها الاحتياطية.</div>
            </div>` : ''}
          </div>

          <div class="ce-grid-2" style="margin-top:14px;">
            <div class="ce-card">
              <div class="ce-card-head">
                <h2>${ic('checkCircle', 18)}<span>فحص صحة النظام وجرد البيانات الشخصية</span></h2>
                <button class="btn outline small" type="button" id="runHealthBtn">إعادة الفحص</button>
              </div>
              ${
                ((data.health || {}).checks || []).map((chk) => `
                  <div class="ce-doc-row">
                    <div><strong>${esc(chk.label)}</strong>${chk.detail ? `<div class="muted" style="font-size:12px;">${esc(chk.detail)}</div>` : ''}</div>
                    <span class="ce-tag ${chk.status === 'ok' ? 'ok' : 'bad'}">${chk.status === 'ok' ? 'سليم' : 'تنبيه'}</span>
                  </div>
                `).join('')
              }
              <div class="ce-doc-row">
                <span>جرد الأعمدة الشخصية (PII Inventory)</span>
                <span class="ce-tag ${(data.pii_inventory || {}).plaintext_values ? 'warn' : 'ok'}">${(data.pii_inventory || {}).plaintext_values || 0} قيمة غير مشفّرة</span>
              </div>
              <div class="ce-doc-row"><span>حجم قاعدة البيانات</span><span class="mono">${fmtBytes(data.system.db_bytes)}</span></div>
              <div class="ce-doc-row"><span>سلسلة التدقيق / الترقيم</span><span class="ce-tag ${audit.ok && num.ok ? 'ok' : 'bad'}">${audit.ok ? '✓ تدقيق' : '✗ تدقيق'} · ${num.ok ? `✓ ترقيم (${num.chained})` : '✗ ترقيم'}</span></div>
            </div>

            <div class="ce-card">
              <div class="ce-card-head">
                <h2>${ic('save', 18)}<span>النسخ الاحتياطي وفحص الاستعادة</span></h2>
              </div>
              <p class="explain">تُصدَّر لقطة SQLite متسقة مع كامل المرفقات وسجل التدقيق، ويمكنك اختبار صلاحية أي نسخة احتياطية للاستعادة داخل مجلد معزول دون المساس بقاعدتك الحالية.</p>
              <div class="inline" style="gap:8px;flex-wrap:wrap;margin-top:10px;">
                <button class="btn primary small" type="button" id="setOpenBackupBtn">مركز النسخ الاحتياطي والتدقيق</button>
              </div>
            </div>
          </div>

          <div class="ce-card" id="settingsLibrarySection" style="margin-top:14px;">
            <div class="ce-card-head">
              <h2>${ic('doc', 18)}<span>القوالب المرجعية الرسمية (ثابتة)</span></h2>
              <div class="inline" style="gap:8px;flex-wrap:wrap;">
                <button class="btn outline small" type="button" id="libGoModels">${ic('list', 15)}<span>إدارة نماذج العقود</span></button>
                <button class="btn primary small" type="button" id="libInstall">${ic('checkCircle', 15)}<span>إعادة تثبيت وتحقق SHA-256</span></button>
              </div>
            </div>
            ${p.reconciliation ? `<p class="muted" style="margin-bottom:10px;">${esc(p.reconciliation)}</p>` : ''}
            <div class="notice warm" style="margin-bottom:14px;">
              <strong>للقراءة والتحقق فقط:</strong>
              القالب المرجعي موحّد وثابت في محرك Python (ملفات <code>.docx</code> الرسمية للترويسة والإطار والخاتمة)، ولا يتغيّر من داخل البرنامج — تعديله يتم برمجيًا أو خارج البرنامج فقط.
              لإضافة أو تعديل <strong>صياغة العقود وبنودها</strong> استخدم شاشة <strong>نماذج العقود</strong>.
            </div>
            <div class="ce-kpis" style="margin-bottom:14px;">
              <div class="ce-kpi"><span>الأنواع المعروضة</span><strong>${p.observed_rows || 0}</strong></div>
              <div class="ce-kpi ok"><span>مثبّتة بايت-ببايت</span><strong>${p.installed || 0}</strong></div>
              <div class="ce-kpi warn"><span>بلا ملف في المرجع</span><strong>${p.no_file_in_reference || 0}</strong></div>
              <div class="ce-kpi warn"><span>مسارات معطوبة (404)</span><strong>${(p.broken_path || []).length}</strong></div>
            </div>
            <div class="ce-table-wrap">
              <table class="ce-table">
                <thead><tr><th>المجموعة</th><th>النوع</th><th>المفتاح</th><th>الحالة</th><th>البصمة</th><th></th></tr></thead>
                <tbody>
                  ${libRows.map((r) => {
                    const cls = r.status === 'INSTALLED' ? 'ok' : r.status === 'BROKEN_PATH' ? 'bad' : 'warn';
                    return `
                      <tr>
                        <td class="muted">${esc(r.group)}</td>
                        <td><strong>${esc(r.label)}</strong>${r.note ? `<div class="muted" style="font-size:12px;">${esc(r.note)}</div>` : ''}</td>
                        <td><span class="mono">${esc(r.key)}</span></td>
                        <td><span class="ce-tag ${cls}">${esc(r.status)}</span></td>
                        <td>${r.sha256 ? `<span class="mono">${esc(r.sha256.slice(0, 14))}…</span>` : '—'}</td>
                        <td>${r.status === 'INSTALLED' ? `<button class="btn outline small" type="button" data-tpl-report="${esc(r.key)}">فحص</button>` : ''}</td>
                      </tr>
                    `;
                  }).join('')}
                </tbody>
              </table>
            </div>
          </div>

          <div class="ce-card" style="margin-top:14px;">
            <div class="ce-card-head">
              <h2>${ic('list', 18)}<span>سجل التدقيق الأخير</span></h2>
            </div>
            <div class="ce-table-wrap">
              <table class="ce-table">
                <thead><tr><th>#</th><th>الوقت</th><th>الفاعل</th><th>الإجراء</th><th>التفاصيل</th><th>المرجع</th></tr></thead>
                <tbody>
                  ${(data.audit_entries || []).slice(0, 25).map((e) => `
                    <tr>
                      <td class="mono">${e.id}</td>
                      <td class="mono">${shortDate(e.at)}</td>
                      <td>${esc(e.actor)}</td>
                      <td><span class="mono">${esc(e.action)}</span></td>
                      <td>${esc(e.detail)}</td>
                      <td><span class="ce-tag">${esc(e.req_ref)}</span></td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelector('#officeForm').onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.currentTarget);
      const fields = Object.fromEntries(fd.entries());
      try {
        await CE.call('save_office_identity', { fields });
        toast('تم حفظ هوية المكتب');
        await renderSettings(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    root.querySelector('#followupSetForm').onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ev.currentTarget);
      try {
        await CE.call('set_followup_settings', {
          stale_days: Number(fd.get('stale_days')),
          reminder_days: Number(fd.get('reminder_days')),
          channel: String(fd.get('channel') || 'هاتف'),
        });
        toast('تم حفظ سياسة المتابعة');
        await renderSettings(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    const signRuleForm = root.querySelector('#signingRuleDefaultForm');
    if (signRuleForm) {
      signRuleForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.currentTarget);
        try {
          await CE.call('set_signing_date_rule', { rule: String(fd.get('rule') || 'last') });
          toast('تم حفظ قاعدة تاريخ الإمضاء الافتراضية');
          await renderSettings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const idleForm = root.querySelector('#idleLockForm');
    if (idleForm) {
      idleForm.onsubmit = async (ev) => {
        ev.preventDefault();
        try {
          const mins = Number(new FormData(ev.currentTarget).get('minutes') || 0);
          await CE.call('set_idle_lock', { minutes: mins });
          toast(mins ? `تم ضبط القفل التلقائي على ${mins} دقيقة` : 'تم تعطيل القفل التلقائي');
          await renderSettings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const unlockBtn = root.querySelector('#secUnlockEncBtn');
    if (unlockBtn) {
      unlockBtn.onclick = () => {
        openModal({
          title: 'فتح الخزنة بعبارة المرور',
          icon: 'scales',
          bodyHtml: `<form id="encUnlockForm"><label class="formlabel">عبارة المرور *<input type="password" name="pass" required /></label></form>`,
          footHtml: `<button class="btn primary" type="submit" form="encUnlockForm">فتح</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { setError, close }) {
            content.querySelector('#encUnlockForm').onsubmit = async (ev) => {
              ev.preventDefault();
              try {
                const res = await CE.call('unlock_encryption', { passphrase: String(new FormData(ev.currentTarget).get('pass') || '') });
                if (!res.unlocked) throw new Error('عبارة المرور غير صحيحة');
                toast('تم فتح الخزنة');
                close();
                await renderSettings(root);
              } catch (err) {
                setError(err.message);
              }
            };
          },
        });
      };
    }

    const lockBtn = root.querySelector('#secLockEncBtn');
    if (lockBtn) {
      lockBtn.onclick = async () => {
        try {
          await CE.call('lock_encryption');
          toast('تم قفل الخزنة');
          await renderSettings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const rotBtn = root.querySelector('#secRotateEncBtn');
    if (rotBtn) {
      rotBtn.onclick = () => {
        openModal({
          title: 'تغيير عبارة المرور المحلية',
          icon: 'scales',
          bodyHtml: `<form id="encRotForm" class="stack" style="gap:10px;"><label class="formlabel">العبارة الحالية *<input type="password" name="current" required /></label><label class="formlabel">العبارة الجديدة (8 محارف+) *<input type="password" name="new" minlength="8" required /></label></form>`,
          footHtml: `<button class="btn primary" type="submit" form="encRotForm">تحديث عبارة المرور</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { setError, close }) {
            content.querySelector('#encRotForm').onsubmit = async (ev) => {
              ev.preventDefault();
              const fd = new FormData(ev.currentTarget);
              try {
                await CE.call('rotate_passphrase', { current: String(fd.get('current') || ''), new: String(fd.get('new') || '') });
                toast('تم تغيير عبارة المرور بنجاح');
                close();
                await renderSettings(root);
              } catch (err) {
                setError(err.message);
              }
            };
          },
        });
      };
    }

    const healthBtn = root.querySelector('#runHealthBtn');
    if (healthBtn) {
      healthBtn.onclick = async () => {
        try {
          await CE.call('health_check');
          toast('تم تحديث فحص الصحة وجرد البيانات الشخصية');
          await renderSettings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const setBkBtn = root.querySelector('#setOpenBackupBtn');
    if (setBkBtn) setBkBtn.onclick = () => features.openBackupModal();

    const libGoModels = root.querySelector('#libGoModels');
    if (libGoModels) libGoModels.onclick = () => navigate('models');

    const libInstall = root.querySelector('#libInstall');
    if (libInstall) {
      libInstall.onclick = async () => {
        try {
          await CE.call('install_library');
          toast('تم التحقق من القوالب وإعادة تثبيتها');
          state.settingsAnchor = 'library';
          await renderSettings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    root.querySelectorAll('[data-tpl-report]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const rep = await CE.call('template_report', { key: btn.dataset.tplReport });
          openModal({
            title: `تقرير القالب: ${btn.dataset.tplReport}`,
            icon: 'doc',
            wide: true,
            bodyHtml: `<pre style="direction:ltr;text-align:left;background:#f5f7f8;padding:14px;border-radius:8px;overflow:auto;font-size:12.5px;max-height:55vh;">${esc(JSON.stringify(rep, null, 2))}</pre>`,
            footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
          });
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    if (state.settingsAnchor === 'library') {
      state.settingsAnchor = null;
      const libEl = root.querySelector('#settingsLibrarySection');
      if (libEl && typeof libEl.scrollIntoView === 'function') {
        libEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* MODALS                                                              */
  /* ------------------------------------------------------------------ */
  async function openNewDepotModal() {
    try {
      const security = await CE.call('security_status');
      if (security.locked) {
        openModal({
          title: 'فتح البيانات المشفّرة سابقًا', icon: 'scales',
          bodyHtml: `<p class="explain">البيانات مشفّرة من إعداد سابق والخزنة مقفلة؛ افتحها بعبارة المرور للمتابعة.</p><p class="muted">التشفير يحمي الخزنة والأعمدة المصنّفة، لكنه لا يشفّر ملف SQLite كاملًا؛ فعّل تشفير القرص أيضًا.</p>`,
          footHtml: `<button class="btn primary" type="button" id="goVaultSettings">إعدادات الأمان</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { close }) {
            content.querySelector('#goVaultSettings').onclick = () => { close(); navigate('settings'); };
          },
        });
        return;
      }
    } catch (err) { toast(err.message, 'error'); return; }
    const types = (state.meta && state.meta.act_types) || ['بيع عقار'];
    openModal({
      title: 'تسجيل ملف إيداع جديد',
      icon: 'plus',
      bodyHtml: `
        <form id="newDepotForm">
          <div class="ce-form-grid">
            <label class="formlabel">الطرف الأول *<input name="party1" required placeholder="الاسم الكامل" /></label>
            <label class="formlabel">الطرف الثاني<input name="party2" placeholder="الاسم الكامل" /></label>
            <label class="formlabel">نوع العقد<select name="type_label">${types.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join('')}</select></label>
            <label class="formlabel">القيمة المصرحة (دج)<input type="number" step="0.01" name="declared_value" value="0" /></label>
            <label class="formlabel">هاتف الطرف الأول<input name="phone1" dir="ltr" /></label>
            <label class="formlabel">هاتف الطرف الثاني<input name="phone2" dir="ltr" /></label>
          </div>
          <label class="formlabel">ملاحظات الاستقبال<textarea name="note" rows="2"></textarea></label>
        </form>
      `,
      footHtml: `
        <button class="btn primary" type="submit" form="newDepotForm">إنشاء الملف</button>
        <button class="btn outline" type="button" data-close-dlg>إلغاء</button>
      `,
      onMount(content, { setError, close }) {
        content.querySelector('#newDepotForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            const res = await CE.call('create_depot', {
              party1: fd.get('party1'),
              party2: fd.get('party2'),
              type_label: fd.get('type_label'),
              declared_value: Number(fd.get('declared_value') || 0),
              phone1: fd.get('phone1'),
              phone2: fd.get('phone2'),
              note: fd.get('note'),
            });
            close();
            toast(`تم إنشاء الملف #${res.view.depot.ref_no}`);
            await navigate('editor', res.depot_id);
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openReasonModal(title, label, onConfirm) {
    openModal({
      title,
      icon: 'warn',
      bodyHtml: `<form id="reasonForm"><label class="formlabel">${esc(label)}<textarea name="reason" required placeholder="اكتب سببًا واضحًا يُحفظ في سجل التدقيق…"></textarea></label></form>`,
      footHtml: `<button class="btn primary" type="submit" form="reasonForm">تأكيد</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
      onMount(content, { setError, close }) {
        content.querySelector('#reasonForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const reason = new FormData(ev.currentTarget).get('reason');
          try {
            await onConfirm(String(reason || ''));
            close();
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openApproveModal(detail) {
    const d = detail || state.depotDetail || {};
    const readiness = d.readiness || {};
    const wc = d.working_copy || {};
    const blocking = readiness.blocking || [];
    const wcWarning = !wc.up_to_date
      ? `<div class="notice warm" style="margin-bottom:10px;"><strong>تنبيه نسخة العمل:</strong> ${esc(wc.reason || 'لم تُحمَّل نسخة العمل المطابقة بعد — حمّل نسخة العمل قبل الاعتماد.')}</div>`
      : `<div class="notice" style="margin-bottom:10px;">بصمة نسخة العمل مطابقة للمسوّدة الحالية (<span class="mono">${esc(String(wc.downloaded_fingerprint || '').slice(0, 14))}…</span>).</div>`;
    const blockingHtml = blocking.length
      ? `<div class="notice warm" style="margin-bottom:10px;"><strong>عوائق الاعتماد الحالية:</strong><ul style="margin:6px 18px 0 0;">${blocking.map((b) => `<li>${esc(b.message)}</li>`).join('')}</ul></div>`
      : '';

    openModal({
      title: 'اعتماد النسخة الموقّعة وتجميد المسوّدة',
      icon: 'checkCircle',
      bodyHtml: `
        <div class="notice" style="margin-bottom:10px;">سيقوم المحرك بتثبيت بصمة المستند وإنشاء إشهاد غير قابل للتعديل وتجميد المسوّدة، ثم تُفتح الفهرسة في السجل.</div>
        ${wcWarning}
        ${blockingHtml}
        <form id="approveForm" style="margin-top:10px;">
          <label class="formlabel">اسم الموقّع / المعتمد<input name="signer" value="local" required /></label>
          <label class="formlabel">ملاحظات الاعتماد<textarea name="notes" rows="2"></textarea></label>
        </form>
      `,
      footHtml: `
        ${!wc.up_to_date ? `<button class="btn outline" type="button" id="approveDownloadWcBtn">تحميل نسخة العمل الآن</button>` : ''}
        <button class="btn primary" type="submit" form="approveForm">اعتماد وتجميد الآن</button>
        <button class="btn outline" type="button" data-close-dlg>إلغاء</button>
      `,
      onMount(content, { setError, close }) {
        const dlBtn = document.querySelector('#approveDownloadWcBtn');
        if (dlBtn) {
          dlBtn.onclick = async () => {
            try {
              const res = await CE.call('download_working_copy', { depot_id: state.depotId, template_key: 'acte' });
              if (res.download) downloadBase64(res.download.content_b64, res.download.filename, res.download.mime);
              close();
              toast('تم تحميل نسخة العمل المطابقة');
              await renderEditor(document.getElementById('screenRoot'));
            } catch (err) {
              setError(err.message);
            }
          };
        }
        content.querySelector('#approveForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            await CE.call('approve', {
              depot_id: state.depotId,
              signer: String(fd.get('signer') || 'local'),
              notes: String(fd.get('notes') || ''),
            });
            close();
            toast('تم اعتماد النسخة الموقّعة وتجميد المسوّدة ببصمة SHA-256');
            await renderEditor(document.getElementById('screenRoot'));
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openSigningDatesModal(detail) {
    const d = detail || state.depotDetail || {};
    const signing = d.signing || {};
    let items = (signing.dates || d.signing_dates || []).map((x) => ({
      signed_at: x.signed_at || '',
      party_label: x.party_label || '',
      note: x.note || '',
      is_designated: !!x.is_designated,
    }));
    let selectedRule = (d.depot && d.depot.signing_date_rule) || '';

    openModal({
      title: 'ترتيب تواريخ الإمضاء وتاريخ العقد',
      icon: 'date',
      wide: true,
      bodyHtml: `<div id="signingModalBody"></div>`,
      footHtml: `
        <button class="btn primary" type="button" id="saveSigningDatesBtn">حفظ تواريخ الإمضاء</button>
        <button class="btn outline" type="button" data-close-dlg>إغلاق</button>
      `,
      onMount(content, { setError, close }) {
        const host = content.querySelector('#signingModalBody');
        const rules = (state.meta && state.meta.signing_rules) || [
          { key: 'last', label: 'آخر تاريخ إمضاء' },
          { key: 'first', label: 'أول تاريخ إمضاء' },
          { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
        ];

        const syncFromInputs = () => {
          const ruleSel = host.querySelector('#sdRuleSelect');
          if (ruleSel) selectedRule = ruleSel.value;
          host.querySelectorAll('[data-sd-row]').forEach((rowEl, idx) => {
            if (!items[idx]) return;
            items[idx].signed_at = rowEl.querySelector('[data-sd-field="signed_at"]').value;
            items[idx].party_label = rowEl.querySelector('[data-sd-field="party_label"]').value;
            items[idx].note = rowEl.querySelector('[data-sd-field="note"]').value;
            items[idx].is_designated = rowEl.querySelector('[data-sd-field="is_designated"]').checked;
          });
        };

        const renderBody = () => {
          host.innerHTML = `
            <div class="notice" style="margin-bottom:12px;">
              تُسجَّل تواريخ الإمضاء بالترتيب (1، 2، 3…) ويستخلص المحرك <strong>تاريخ العقد الرسمي</strong> تلقائيًا وفق القاعدة المحدّدة.
            </div>
            <label class="formlabel" style="margin-bottom:12px;">قاعدة اختيار التاريخ لهذا العقد
              <select id="sdRuleSelect">
                <option value="" ${selectedRule === '' ? 'selected' : ''}>الافتراضي للمكتب (${esc(signing.office_default_rule || 'last')})</option>
                ${rules.map((r) => `<option value="${esc(r.key)}" ${selectedRule === r.key ? 'selected' : ''}>${esc(r.label)}</option>`).join('')}
              </select>
            </label>
            <div class="stack" style="gap:8px;">
              ${
                items.length
                  ? items.map((it, idx) => `
                      <div class="ce-doc-row" data-sd-row="${idx}" style="align-items:flex-end;gap:8px;flex-wrap:wrap;">
                        <strong style="min-width:24px;">${idx + 1}.</strong>
                        <label class="formlabel" style="margin:0;flex:1;min-width:140px;">التاريخ *<input type="date" data-sd-field="signed_at" value="${esc(it.signed_at)}" required /></label>
                        <label class="formlabel" style="margin:0;flex:1.2;min-width:150px;">الطرف الموقّع<input data-sd-field="party_label" value="${esc(it.party_label)}" placeholder="مثال: البائع" /></label>
                        <label class="formlabel" style="margin:0;flex:1.4;min-width:150px;">ملاحظة<input data-sd-field="note" value="${esc(it.note)}" placeholder="مكان أو صفة التوقيع" /></label>
                        <label class="checkbox" style="margin:0 4px;">
                          <input type="radio" name="sdDesignated" data-sd-field="is_designated" ${it.is_designated ? 'checked' : ''} />
                          <span>معيّن</span>
                        </label>
                        <div class="inline" style="gap:4px;">
                          <button class="btn ghost small" type="button" data-sd-up="${idx}" ${idx === 0 ? 'disabled' : ''}>↑</button>
                          <button class="btn ghost small" type="button" data-sd-down="${idx}" ${idx === items.length - 1 ? 'disabled' : ''}>↓</button>
                          <button class="btn ghost small redText" type="button" data-sd-del="${idx}">حذف</button>
                        </div>
                      </div>
                    `).join('')
                  : `<div class="muted" style="padding:10px 0;">لا توجد تواريخ إمضاء بعد. أضف أول تاريخ أدناه.</div>`
              }
            </div>
            <div style="margin-top:12px;">
              <button class="btn outline small" type="button" id="addSdRowBtn">${ic('plus', 14)}<span>إضافة تاريخ إمضاء</span></button>
            </div>
          `;

          host.querySelector('#addSdRowBtn').onclick = () => {
            syncFromInputs();
            items.push({ signed_at: new Date().toISOString().slice(0, 10), party_label: '', note: '', is_designated: items.length === 0 });
            renderBody();
          };
          host.querySelectorAll('[data-sd-up]').forEach((b) => {
            b.onclick = () => {
              syncFromInputs();
              const i = Number(b.dataset.sdUp);
              if (i > 0) { const t = items[i - 1]; items[i - 1] = items[i]; items[i] = t; }
              renderBody();
            };
          });
          host.querySelectorAll('[data-sd-down]').forEach((b) => {
            b.onclick = () => {
              syncFromInputs();
              const i = Number(b.dataset.sdDown);
              if (i < items.length - 1) { const t = items[i + 1]; items[i + 1] = items[i]; items[i] = t; }
              renderBody();
            };
          });
          host.querySelectorAll('[data-sd-del]').forEach((b) => {
            b.onclick = () => {
              syncFromInputs();
              items.splice(Number(b.dataset.sdDel), 1);
              renderBody();
            };
          });
        };

        renderBody();

        const saveBtn = document.querySelector('#saveSigningDatesBtn');
        if (saveBtn) {
          saveBtn.onclick = async () => {
            syncFromInputs();
            try {
              await CE.call('set_signing_dates', {
                depot_id: state.depotId,
                items: items.map((x) => ({
                  signed_at: String(x.signed_at || '').trim(),
                  party_label: String(x.party_label || '').trim(),
                  note: String(x.note || '').trim(),
                  is_designated: x.is_designated ? 1 : 0,
                })),
                rule: selectedRule,
              });
              close();
              toast('تم حفظ تواريخ الإمضاء وتحديث تاريخ العقد');
              await renderEditor(document.getElementById('screenRoot'));
            } catch (err) {
              setError(err.message);
            }
          };
        }
      },
    });
  }

  function openExportModal(detail) {
    const tpls = detail.export_templates || [];
    openModal({
      title: 'تصدير مستند Word عبر المحرك',
      icon: 'download',
      bodyHtml: `
        <p class="explain">تُحقن البيانات والبنود داخل القوالب الأصلية المحفوظة بايت-ببايت في Python.</p>
        <div class="stack">
          ${tpls.map((t) => `
            <button class="rowitem" type="button" data-exp-key="${esc(t.key)}">
              <div class="itemText"><b>${esc(t.label)}</b><small>${esc(t.group)} — <span class="mono">${esc(t.key)}.docx</span></small></div>
              ${ic('download', 17)}
            </button>
          `).join('')}
        </div>
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      onMount(content, { setError, close }) {
        content.querySelectorAll('[data-exp-key]').forEach((btn) => {
          btn.onclick = async () => {
            try {
              const res = await CE.call('export_document', { depot_id: state.depotId, template_key: btn.dataset.expKey });
              const dl = await CE.call('download_file', { generated_id: res.file.id });
              downloadBase64(dl.content_b64, dl.filename, dl.mime);
              toast(`تم تصدير الملف: \u200E${dl.filename}`);
              close();
              await renderEditor(document.getElementById('screenRoot'));
            } catch (err) {
              setError(err.message);
            }
          };
        });
      },
    });
  }

  function openIntegrationModal(kind) {
    const isReg = kind === 'registration';
    openModal({
      title: isReg ? 'تسجيل مرجع التسجيل' : 'تسجيل مرجع الشهر العقاري',
      icon: 'link',
      bodyHtml: `
        <form id="intForm">
          <div class="ce-form-grid">
            <label class="formlabel">رقم المرجع *<input name="ref_no" required /></label>
            <label class="formlabel">التاريخ *<input type="date" name="ref_date" required value="${new Date().toISOString().slice(0, 10)}" /></label>
            <label class="formlabel">${isReg ? 'مكتب التسجيل *' : 'المحافظة العقارية *'}<input name="office_name" required /></label>
            <label class="formlabel">الرسوم (دج)<input type="number" step="0.01" name="tax" value="0" /></label>
          </div>
          <label class="formlabel">ملاحظة<textarea name="note" rows="2"></textarea></label>
        </form>
      `,
      footHtml: `<button class="btn primary" type="submit" form="intForm">حفظ المرجع</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
      onMount(content, { setError, close }) {
        content.querySelector('#intForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            if (isReg) {
              await CE.call('record_registration', {
                depot_id: state.depotId,
                ref_no: fd.get('ref_no'),
                ref_date: fd.get('ref_date'),
                office_name: fd.get('office_name'),
                tax: Number(fd.get('tax') || 0),
                note: fd.get('note'),
              });
            } else {
              await CE.call('record_publication', {
                depot_id: state.depotId,
                ref_no: fd.get('ref_no'),
                ref_date: fd.get('ref_date'),
                conservancy: fd.get('office_name'),
                tax: Number(fd.get('tax') || 0),
                note: fd.get('note'),
              });
            }
            close();
            toast('تم تسجيل المرجع بنجاح');
            await renderEditor(document.getElementById('screenRoot'));
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openDeliveryModal() {
    openModal({
      title: 'تسجيل تسليم الوثيقة',
      icon: 'checkCircle',
      bodyHtml: `
        <form id="delivForm">
          <div class="ce-form-grid">
            <label class="formlabel">نوع الوثيقة *<input name="doc_kind" value="نسخة العقد" required /></label>
            <label class="formlabel">اسم المستلم *<input name="recipient" required /></label>
            <label class="formlabel">رقم الوصل/المرجع<input name="ref_no" /></label>
          </div>
          <label class="formlabel">ملاحظة<textarea name="note" rows="2"></textarea></label>
        </form>
      `,
      footHtml: `<button class="btn primary" type="submit" form="delivForm">تسجيل التسليم</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
      onMount(content, { setError, close }) {
        content.querySelector('#delivForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            await CE.call('deliver', {
              depot_id: state.depotId,
              doc_kind: fd.get('doc_kind'),
              recipient: fd.get('recipient'),
              ref_no: fd.get('ref_no'),
              note: fd.get('note'),
            });
            close();
            toast('تم تسجيل التسليم');
            await renderEditor(document.getElementById('screenRoot'));
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  async function openFollowupModal(depotId) {
    const detail = await CE.call('depot_detail', { depot_id: depotId });
    const history = detail.followups || [];
    openModal({
      title: `متابعة الملف #${detail.depot.ref_no}`,
      icon: 'users',
      wide: true,
      bodyHtml: `
        <div class="notice" style="margin-bottom:12px;">حالة الوثائق (مؤشر معلوماتي): <strong>${esc((detail.docs_completeness && detail.docs_completeness.label) || 'لا توجد وثائق مرفقة')}</strong></div>
        <form id="fuForm">
          <div class="ce-form-grid">
            <label class="formlabel">النوع
              <select name="kind">
                <option value="call">اتصال هاتفي</option>
                <option value="visit">زيارة</option>
                <option value="sms">رسالة نصية</option>
                <option value="note">ملاحظة</option>
              </select>
            </label>
            <label class="formlabel">جهة الاتصال<input name="contact" value="${esc(detail.depot.party1)}" /></label>
            <label class="formlabel">موعد المتابعة القادم<input type="date" name="next_action_at" /></label>
            <label class="formlabel">القناة<input name="channel" value="هاتف" /></label>
          </div>
          <label class="formlabel">ملاحظات المتابعة<textarea name="note" rows="2"></textarea></label>
          <button class="btn primary small" type="submit">إضافة سجل متابعة</button>
        </form>
        <hr />
        <div class="sub">السجل (${history.length})</div>
        ${
          history.length
            ? history.map((h) => `<div class="ce-doc-row"><div><strong>${esc(h.kind)} — ${esc(h.contact)}</strong><div class="muted">${esc(h.note || '')}</div></div><span class="mono">${shortDate(h.created_at)}</span></div>`).join('')
            : `<div class="muted">لا توجد متابعات مسجلة بعد.</div>`
        }
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      onMount(content, { setError, close }) {
        content.querySelector('#fuForm').onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.currentTarget);
          try {
            await CE.call('log_followup', {
              depot_id: depotId,
              kind: fd.get('kind'),
              contact: fd.get('contact'),
              note: fd.get('note'),
              next_action_at: fd.get('next_action_at'),
              channel: fd.get('channel'),
            });
            toast('تم تسجيل المتابعة');
            close();
            if (state.screen === 'editor') await renderEditor(document.getElementById('screenRoot'));
            if (state.screen === 'reception') await renderReception(document.getElementById('screenRoot'));
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openSnapshotsModal(detail) {
    const snaps = detail.snapshots || [];
    openModal({
      title: 'سجل لقطات المسوّدة والمقارنة',
      icon: 'clock',
      wide: true,
      bodyHtml: snaps.length
        ? `<div class="stack">${snaps.map((s) => `
            <div class="rowitem">
              <div class="itemText"><b>لقطة #${s.revision} ${s.current ? '(الحالية)' : ''}</b><small>${esc(s.reason)} · ${shortDate(s.created_at)} · ${s.chars} حرف</small></div>
              <div class="inline" style="gap:6px;">
                ${!s.current ? `<button class="btn ghost small" type="button" data-diff-snap="${s.revision}">مقارنة الفروق</button>` : ''}
                ${!s.current && !(detail.draft && detail.draft.frozen) ? `<button class="btn outline small" type="button" data-restore-snap="${s.revision}">استعادة</button>` : ''}
              </div>
            </div>
          `).join('')}</div>`
        : `<div class="muted">لا توجد لقطات محفوظة بعد.</div>`,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      onMount(content, { setError, close }) {
        content.querySelectorAll('[data-diff-snap]').forEach((btn) => {
          btn.onclick = () => features.openSnapshotDiffModal(Number(btn.dataset.diffSnap));
        });
        content.querySelectorAll('[data-restore-snap]').forEach((btn) => {
          btn.onclick = async () => {
            try {
              await CE.call('restore_snapshot', { depot_id: state.depotId, revision: Number(btn.dataset.restoreSnap) });
              state.dirtyMd = false;
              close();
              toast('تمت استعادة اللقطة كإصدار جديد');
              await renderEditor(document.getElementById('screenRoot'));
            } catch (err) {
              setError(err.message);
            }
          };
        });
      },
    });
  }

  function openRevisionsModal(detail) {
    const revs = detail.revisions || [];
    openModal({
      title: 'سجل الإصدارات والاعتمادات',
      icon: 'copy',
      wide: true,
      bodyHtml: revs.length
        ? `<div class="stack">${revs.map((r) => `
            <div class="rowitem">
              <div class="itemText">
                <b>الإصدار R${r.revision_no} ${r.current ? '(الحالي)' : ''} ${r.frozen ? '· مقفول' : ''}</b>
                <small>${esc(r.reason || 'إصدار أول')} · ${r.attestation ? 'إشهاد: ' + esc(r.attestation) : 'غير معتمد بعد'}</small>
              </div>
              ${r.docx_sha ? `<span class="mono">${esc(r.docx_sha.slice(0, 12))}…</span>` : ''}
            </div>
          `).join('')}</div>`
        : `<div class="muted">لا توجد إصدارات مسجلة.</div>`,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
    });
  }

  async function openPreviewReportModal() {
    try {
      const rep = await CE.call('template_report_for_depot', { depot_id: state.depotId, template_key: 'acte' });
      const missing = rep.missing_in_context || [];
      const unused = rep.unused_tokens || [];
      const problems = rep.structure_problems || [];
      openModal({
        title: 'فحص القالب المرجعي (acte.docx) مقابل العقد النشط',
        icon: 'eye',
        wide: true,
        bodyHtml: `
          <div class="ce-kpis">
            <div class="ce-kpi ${problems.length ? 'warn' : 'ok'}"><span>سلامة بنية الكتل</span><strong>${problems.length ? problems.length + ' تنبيه' : 'سليمة'}</strong></div>
            <div class="ce-kpi ${missing.length ? 'warn' : 'ok'}"><span>رموز بلا مصدر في العقد</span><strong>${missing.length}</strong></div>
            <div class="ce-kpi"><span>حقول غير مستعملة بالقالب</span><strong>${unused.length}</strong></div>
          </div>
          ${problems.length ? `<div class="notice warm">${problems.map((p) => `<div>• ${esc(p)}</div>`).join('')}</div>` : '<div class="notice">بنية حلقات وشروط القالب سليمة 100%.</div>'}
          ${missing.length ? `<div class="notice warm" style="margin-top:10px;">رموز غير مغطّاة بسياق هذا العقد: ${esc(missing.join('، '))}</div>` : ''}
          ${unused.length ? `<div class="notice" style="margin-top:10px;">قيم موجودة لكن القالب لا يذكرها: ${esc(unused.slice(0, 12).join('، '))}</div>` : ''}
        `,
        footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      });
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  function openTimelineModal(detail) {
    const items = detail.timeline || [];
    openModal({
      title: 'المسار الزمني وسلسلة التدقيق للملف',
      icon: 'list',
      wide: true,
      bodyHtml: items.length
        ? items.map((t) => `<div class="ce-doc-row"><div><strong>${esc(t.label)}</strong><div class="muted">${esc(t.detail)}</div></div><span class="mono">${shortDate(t.at)}</span></div>`).join('')
        : `<div class="muted">لا توجد أحداث مسجلة بعد.</div>`,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
    });
  }

  function openAuthoringHelpModal() {
    openModal({
      title: 'قواعد صياغة المحرك (contract-engine)',
      icon: 'help',
      bodyHtml: `
        <div class="guide">
          <div><h3>1. فتح البنود</h3><p>اكتب <code># عنوان البند</code> في بداية السطر ليُفهرس تلقائيًا في اللوحة اليمنى.</p></div>
          <div><h3>2. المتغيرات التفاعلية</h3><p>اكتب <code>[اسم المتغير]</code> داخل متن البند؛ تكرار الاسم نفسه يعني تعبئة موحدة لمرة واحدة.</p></div>
          <div><h3>3. الأنواع الدلالية (12 نوعًا)</h3><p>اختر نوع كل متغير (مبلغ، تاريخ بالحروف، مساحة م²، شخص طبيعي…) من اللوحة اليسرى لتطبيق التحقق والكتابة بالحروف.</p></div>
          <div><h3>4. الديباجة والخاتمة</h3><p>لا تكتب الديباجة ولا الخطوط المنقطة ولا «إثباتًا لما ذكر»؛ قالب Word الأصلي يتكفل بها حرفيًا.</p></div>
        </div>
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>فهمت</button>`,
    });
  }

  /* ------------------------------------------------------------------ */
  /* SINGLE-MACHINE AUTH GATE & BOOT                                     */
  /* ------------------------------------------------------------------ */
  function setChromeLocked(locked) {
    const mainNav = document.getElementById('mainNav');
    const newBtn = document.getElementById('topNewDepotBtn');
    const lockBtn = document.getElementById('topLockBtn');
    if (mainNav) {
      mainNav.querySelectorAll('button').forEach((b) => {
        b.disabled = !!locked;
      });
    }
    if (newBtn) newBtn.hidden = !!locked;
    if (lockBtn) lockBtn.hidden = CE.isQt() || !!locked;
  }

  function renderAuthGate(st) {
    setChromeLocked(true);
    const root = document.getElementById('screenRoot');
    const needsSetup = !!(st && st.needsSetup);
    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner" style="max-width:480px;margin:40px auto;">
          <div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('scales', 20)}<span>${needsSetup ? 'تأمين برنامج مَتْن على هذا الحاسوب' : 'فتح جلسة العمل المحلية'}</span></h2>
              <span class="ce-tag ${needsSetup ? 'warn' : 'ok'}">${needsSetup ? 'إعداد أول تشغيل' : 'جلسة محمية'}</span>
            </div>
            <p class="explain">
              ${
                needsSetup
                  ? 'يعمل البرنامج لمستخدم واحد على حاسوب واحد دون حسابات متعددة. عيّن كلمة مرور محلية لحماية الوصول إلى محرك العقود وقاعدة البيانات عبر الواجهة.'
                  : 'أدخل كلمة المرور المحلية لفتح الجلسة والوصول إلى ملفات المكتب.'
              }
            </p>
            <form id="authGateForm" style="display:flex;flex-direction:column;gap:12px;margin-top:14px;">
              <label class="formlabel">كلمة المرور *
                <input type="password" name="passcode" minlength="${needsSetup ? 12 : 1}" maxlength="128" autocomplete="${needsSetup ? 'new-password' : 'current-password'}" required placeholder="${needsSetup ? '12 محرفًا على الأقل' : 'أدخل كلمة المرور'}" />
              </label>
              ${
                needsSetup
                  ? `<label class="formlabel">تأكيد كلمة المرور *
                      <input type="password" name="confirm" minlength="12" maxlength="128" autocomplete="new-password" required placeholder="أعد كتابة كلمة المرور" />
                    </label>`
                  : ''
              }
              <div class="dialogError" id="authGateErr" hidden></div>
              <button class="btn primary" style="width:100%;justify-content:center;" type="submit">${needsSetup ? 'حفظ كلمة المرور والدخول' : 'فتح الجلسة'}</button>
            </form>
          </div>
        </div>
      </div>
    `;

    const form = root.querySelector('#authGateForm');
    const errBox = root.querySelector('#authGateErr');
    const passInput = form.querySelector('input[name="passcode"]');
    if (passInput) passInput.focus();

    form.onsubmit = async (ev) => {
      ev.preventDefault();
      errBox.hidden = true;
      const fd = new FormData(form);
      const passcode = String(fd.get('passcode') || '');
      try {
        if (needsSetup) {
          const confirmVal = String(fd.get('confirm') || '');
          if (passcode !== confirmVal) {
            throw new Error('كلمتا المرور غير متطابقتين');
          }
          await CE.setupAuth(passcode);
          toast('تم إعداد كلمة المرور المحلية بنجاح');
        } else {
          await CE.loginAuth(passcode);
          toast('تم فتح الجلسة');
        }
        await startUnlockedApp();
      } catch (err) {
        errBox.hidden = false;
        errBox.textContent = err.message || String(err);
      }
    };
  }

  let plaintextWarningAccepted = false;

  async function startUnlockedApp() {
    // Old installations may already contain encrypted data; preserve access
    // without asking new offices to configure encryption.
    const security = await CE.call('security_status');
    if (security.locked) {
      setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>فتح البيانات المشفّرة</h1>
          <p class="explain">${security.auto_managed ? 'تعذّر فتح مفتاح النظام تلقائيًا. أدخل رمز الاسترداد الذي حفظته لفتح البيانات؛ لن تُحوّل إلى بيانات غير مشفّرة.' : 'هذه البيانات محمية بعبارة مرور أُعدّت مسبقًا. أدخلها للوصول إلى ملفاتك.'}</p>
          <form id="legacyVaultUnlock" style="display:flex;flex-direction:column;gap:12px;">
            <label class="formlabel">عبارة المرور السابقة<input type="password" name="passphrase" required autocomplete="current-password" /></label>
            <div class="dialogError" id="legacyVaultError" hidden></div>
            <button class="btn primary" type="submit">فتح البيانات</button>
          </form>
        </div></div></div>`;
      const form = root.querySelector('#legacyVaultUnlock');
      form.onsubmit = async (event) => {
        event.preventDefault();
        const error = root.querySelector('#legacyVaultError');
        error.hidden = true;
        try {
          await CE.call('unlock_encryption', { passphrase: String(new FormData(form).get('passphrase') || '') });
          await startUnlockedApp();
        } catch (err) {
          error.hidden = false;
          error.textContent = err.message || String(err);
        }
      };
      form.querySelector('input').focus();
      return;
    }
    if (security.recovery_pending) {
      setChromeLocked(true);
      const result = await CE.call('auto_recovery_code');
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>احفظ رمز الاسترداد</h1>
          <p class="explain">يُفتح المكتب تلقائيًا بمفتاح النظام. لاستعادة النسخ المشفّرة عند فقدان الجهاز، احفظ هذا الرمز خارج الجهاز في مكان آمن. لا يمكن استعادة البيانات المشفّرة دونه إذا فُقد مفتاح النظام.</p>
          <p class="notice" dir="ltr" style="overflow-wrap:anywhere;user-select:all">${esc(result.recovery_code)}</p>
          <form id="recoveryConfirm"><label class="formlabel"><input type="checkbox" required /> حفظت رمز الاسترداد في مكان آمن</label>
          <div class="dialogError" id="recoveryError" hidden></div><button class="btn primary" type="submit">متابعة</button></form>
        </div></div></div>`;
      root.querySelector('#recoveryConfirm').onsubmit = async (event) => {
        event.preventDefault();
        try { await CE.call('ack_auto_recovery'); await startUnlockedApp(); }
        catch (err) { const box = root.querySelector('#recoveryError'); box.textContent = err.message || String(err); box.hidden = false; }
      };
      return;
    }
    if (!security.encryption.configured && !plaintextWarningAccepted) {
      setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>تنبيه: البيانات غير مشفّرة</h1>
          <p class="explain">لم يتوفر مفتاح تلقائي في مخزن النظام أو أن المكتب أُنشئ سابقًا دون تشفير. ستُحفظ الملفات والبيانات والنسخ الاحتياطية دون تشفير. احمِ الجهاز والنسخ، وفَعّل تشفير القرص.</p>
          <button class="btn primary" type="button" id="continuePlain">فهمت، متابعة دون تشفير</button>
        </div></div></div>`;
      root.querySelector('#continuePlain').onclick = async () => {
        plaintextWarningAccepted = true;
        try { await startUnlockedApp(); } catch (err) { toast(err.message || String(err), 'error'); }
      };
      return;
    }
    setChromeLocked(false);
    state.meta = await CE.call('meta');
    renderNav();
    await renderCurrentScreen();
  }

  async function boot() {
    globalThis.UI.hydrateIcons(document);
    features = globalThis.createMatnFeatures({
      state,
      refreshEditor: () => renderEditor(document.getElementById('screenRoot')),
    });
    document.querySelectorAll('#mainNav button').forEach((btn) => {
      btn.onclick = () => navigate(btn.dataset.screen);
    });
    document.getElementById('topNewDepotBtn').onclick = () => openNewDepotModal();

    const lockBtn = document.getElementById('topLockBtn');
    if (lockBtn) {
      lockBtn.onclick = async () => {
        await CE.logoutAuth();
        state.depotDetail = null;
        toast('تم قفل الجلسة');
        const st = await CE.authStatus();
        renderAuthGate(st);
      };
    }

    CE.setOnUnauthorized(async () => {
      try {
        const st = await CE.authStatus();
        renderAuthGate(st);
      } catch (_e) {
        renderAuthGate({ needsSetup: false });
      }
    });

    const attachInput = document.getElementById('ceAttachInput');
    attachInput.onchange = async () => {
      const file = attachInput.files && attachInput.files[0];
      const target = state.attachTarget;
      attachInput.value = '';
      if (!file || !target) return;
      try {
        const content_b64 = await fileToBase64(file);
        await CE.call('attach_document', {
          depot_id: target.depot_id,
          label: target.label,
          filename: file.name,
          content_b64,
          mime: file.type || '',
        });
        toast(`تم إرفاق «${file.name}» ببصمة SHA-256`);
        await renderEditor(document.getElementById('screenRoot'));
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    const docxInput = document.getElementById('ceDocxImportInput');
    if (docxInput) {
      docxInput.onchange = () => {
        const file = docxInput.files && docxInput.files[0];
        docxInput.value = '';
        if (file) features.handleDocxImportFile(file);
      };
    }

    const bkInput = document.getElementById('ceBackupVerifyInput');
    if (bkInput) {
      bkInput.onchange = () => {
        const file = bkInput.files && bkInput.files[0];
        bkInput.value = '';
        if (file) features.handleBackupVerifyFile(file);
      };
    }

    try {
      const st = await CE.authStatus();
      renderNav();
      if (!st.authenticated) {
        renderAuthGate(st);
        return;
      }
      await startUnlockedApp();
    } catch (err) {
      document.getElementById('screenRoot').innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card"><div class="notice warm">تعذّر الاتصال بمحرك Python: ${esc(err.message || String(err))}</div></div></div></div>`;
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
