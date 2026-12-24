(function () {
  'use strict';

  const { esc, fmtBytes, shortDate, toast, openModal } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  function licenseBadge(status) {
    switch (status) {
      case 'active':
        return { cls: 'ok', label: 'نشط' };
      case 'unlicensed':
        return { cls: 'warn', label: 'غير مفعّل' };
      case 'expired':
        return { cls: 'bad', label: 'منتهٍ' };
      case 'transferred':
        return { cls: 'warn', label: 'منقول' };
      case 'device_mismatch':
        return { cls: 'bad', label: 'جهاز مختلف' };
      case 'crypto_unavailable':
        return { cls: 'warn', label: 'التحقق غير متاح' };
      default:
        return { cls: 'bad', label: 'غير صالح' };
    }
  }

  function editionLabel(edition) {
    switch (String(edition || '').toLowerCase()) {
      case 'qa':
        return 'اختبار داخلي (QA)';
      case 'trial':
        return 'تجريبي (Trial)';
      case 'commercial':
        return 'تجاري (Commercial)';
      default:
        return edition || '—';
    }
  }

  M.views.settings = async function renderSettings(root) {
    const features = M.getFeatures();
    const [data, libData] = await Promise.all([
      CE.call('settings'),
      CE.call('library'),
    ]);
    const o = data.office || {};
    const fs = data.followup_settings || {};
    const enc = data.encryption || {};
    const idleMins = data.idle_lock_minutes != null ? data.idle_lock_minutes : 15;
    const lic = data.license || { status: 'unlicensed', device_code: '' };
    const licBadge = licenseBadge(lic.status);
    const docsPolicies = data.docs_policies || [];
    if (!M.state.selectedPolicyType || !docsPolicies.some((dp) => dp.type_label === M.state.selectedPolicyType)) {
      M.state.selectedPolicyType = docsPolicies.length ? docsPolicies[0].type_label : '';
    }
    const activePolicy = docsPolicies.find((dp) => dp.type_label === M.state.selectedPolicyType) || docsPolicies[0] || null;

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
              <p>هوية المكتب الرسمية، ترخيص الجهاز، سياسة الوثائق والمتابعة، والأمن والتدقيق</p>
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

          <div class="ce-card" id="settingsLicenseSection" style="margin-top:14px;">
            <div class="ce-card-head">
              <h2>${ic('scales', 18)}<span>ترخيص الجهاز (بدون اتصال)</span></h2>
              <div class="inline" style="gap:6px;">
                ${
                  lic.enforcement_paused
                    ? `<span class="ce-tag ok" id="licPausedTag">مجمّد مؤقتًا (نسخة تجريبية)</span>${
                        lic.licensed ? `<span class="ce-tag ok" id="licStatusTag">نشط</span>` : ''
                      }`
                    : `<span class="ce-tag ${lic.enforced ? (lic.licensed ? 'ok' : 'warn') : ''}">${lic.enforced ? 'حماية الترخيص مفروضة' : 'بوابة التطوير'}</span>
                       <span class="ce-tag ${licBadge.cls}" id="licStatusTag">${esc(licBadge.label)}</span>`
                }
              </div>
            </div>
            <p class="explain">يُربط الترخيص ببصمة هذا الجهاز فقط باستخدام توقيع Ed25519 دون اتصال بالإنترنت، ويُحفظ خارج مجلد قاعدة البيانات.</p>
            ${
              lic.enforcement_paused
                ? `<div class="notice" id="licPausedNotice" style="margin-bottom:10px;">
                    <strong>الترخيص مجمّد مؤقتًا لهذه النسخة التجريبية:</strong> جميع خصائص البرنامج (التصدير الرسمي، PDF، الوصولات، والأرشفة) مفتوحة بحرية للتجربة دون الحاجة إلى كود أو ملف تفعيل.
                  </div>`
                : lic.enforced
                  ? `<div class="notice ${lic.licensed ? '' : 'warm'}" style="margin-bottom:10px;">
                      ${lic.licensed ? 'الترخيص نشط ومفعل: التصدير الرسمي وإصدار PDF ووصولات التسليم وحزم الأرشيف متاحة.' : 'بوابة الترخيص مفعّلة: التصدير الرسمي وPDF ووصولات التسليم والأرشفة مقيّدة حتى تفعيل ترخيص صالح لهذا الجهاز.'}
                    </div>`
                  : ''
            }
            <div class="ce-doc-row">
              <div>
                <strong>رمز بصمة هذا الجهاز (للعرض السريع)</strong>
                <div class="muted">رمز مختصر للتعريف — لإصدار الترخيص صدّر ملف طلب التفعيل أو أرسل معرّف الجهاز الكامل أدناه</div>
              </div>
              <div class="inline" style="gap:8px;align-items:center;flex-wrap:wrap;">
                <code class="mono" id="licDeviceCode" dir="ltr" style="user-select:all;padding:4px 8px;background:#f5f7f8;border-radius:6px;">${esc(lic.device_code || '—')}</code>
                <button class="btn outline small" type="button" id="licCopyDeviceBtn">نسخ الرمز</button>
                <button class="btn primary small" type="button" id="licExportReqBtn">${ic('download', 14)}<span>تصدير طلب التفعيل (.json)</span></button>
              </div>
            </div>
            <div class="ce-doc-row">
              <div>
                <strong>معرّف الجهاز الكامل (device_id — 64 hex)</strong>
                <div class="muted">المعرّف الكامل المطلوب لتوقيع الترخيص دون اتصال</div>
              </div>
              <div class="inline" style="gap:8px;align-items:center;flex-wrap:wrap;max-width:100%;">
                <code class="mono" id="licDeviceIdFull" dir="ltr" style="user-select:all;padding:4px 8px;background:#f5f7f8;border-radius:6px;font-size:11.5px;word-break:break-all;">${esc(lic.device_id || '—')}</code>
                <button class="btn outline small" type="button" id="licCopyDeviceIdBtn">نسخ المعرّف الكامل</button>
              </div>
            </div>
            ${lic.license_id ? `<div class="ce-doc-row"><span>رقم الترخيص / المكتب</span><span class="mono" dir="ltr">${esc(lic.license_id)}${lic.office_name ? ` — ${esc(lic.office_name)}` : ''}</span></div>` : ''}
            ${lic.edition ? `<div class="ce-doc-row"><span>نوع الترخيص / الصلاحية</span><span id="licEditionSummary">${esc(editionLabel(lic.edition))}${lic.expires_at ? ` · ينتهي في ${esc(shortDate(lic.expires_at))}` : ' · ترخيص دائم'}${lic.max_devices ? ` · أجهزة مسجّلة في البيان: ${esc(lic.max_devices)} (وصفي)` : ''}</span></div>` : ''}
            ${lic.error ? `<div class="notice warm" style="margin-top:10px;">${esc(lic.error)}</div>` : ''}
            <form id="licActivateForm" style="margin-top:12px;">
              <div class="inline" style="gap:8px;flex-wrap:wrap;margin-bottom:8px;align-items:center;">
                <button class="btn outline small" type="button" id="licPickFileBtn">${ic('upload', 14)}<span>اختيار ملف ترخيص (.lic / .json)</span></button>
                <span class="muted" id="licFileNameHint" style="font-size:12px;">أو الصق نص التوقيع JSON أدناه</span>
              </div>
              <label class="formlabel">محتوى ملف الترخيص الموقع
                <textarea id="licContentInput" name="content" rows="3" dir="ltr" placeholder='{"alg":"ed25519","payload":{...},"signature_b64":"..."}'></textarea>
              </label>
              <div class="inline" style="gap:8px;flex-wrap:wrap;margin-top:8px;">
                <button class="btn primary small" type="submit" id="licActivateBtn">${ic('checkCircle', 15)}<span>تفعيل الترخيص على هذا الجهاز</span></button>
                ${lic.status === 'active' ? `<button class="btn outline small redText" type="button" id="licDeactivateBtn">إلغاء التفعيل للنقل إلى جهاز آخر</button>` : ''}
              </div>
            </form>
          </div>

          <div class="ce-card" id="settingsDocsPolicySection" style="margin-top:14px;">
            <div class="ce-card-head">
              <h2>${ic('folder', 18)}<span>سياسة الوثائق الإلزامية حسب نوع العقد</span></h2>
              ${activePolicy ? `<span class="ce-tag ${activePolicy.enforce_before_index ? 'warn' : 'ok'}">${activePolicy.enforce_before_index ? 'إلزامية قبل الفهرسة' : 'اختيارية افتراضيًا'}</span>` : ''}
            </div>
            <p class="explain">افتراضيًا تبقى المرفقات اختيارية ولا تمنع التحرير أو الفهرسة. يمكنك تفعيل إلزامية استكمال الوثائق قبل <strong>فهرسة العقد</strong> لنوع عقد محدد مع إدارة قائمة وثائقه.</p>
            ${
              activePolicy
                ? `
                  <div class="ce-form-grid" style="margin-top:10px;align-items:end;">
                    <label class="formlabel">نوع العقد
                      <select id="docsPolicyTypeSel">
                        ${docsPolicies.map((dp) => `<option value="${esc(dp.type_label)}" ${dp.type_label === activePolicy.type_label ? 'selected' : ''}>${esc(dp.type_label)} (${dp.required_docs.length})</option>`).join('')}
                      </select>
                    </label>
                    <label class="checkbox" style="padding-bottom:10px;">
                      <input type="checkbox" id="docsPolicyEnforceChk" ${activePolicy.enforce_before_index ? 'checked' : ''} />
                      <span>إلزام إرفاق الوثائق الإلزامية قبل الفهرسة لهذا النوع</span>
                    </label>
                  </div>
                  <div style="margin-top:12px;">
                    ${
                      activePolicy.required_docs.length
                        ? activePolicy.required_docs.map((doc) => `
                            <div class="ce-doc-row">
                              <div>
                                <strong>${esc(doc.label)}</strong>
                                <span class="ce-tag ${doc.mandatory ? 'warn' : ''}" style="margin-inline-start:6px;">${doc.mandatory ? 'إلزامية عند التفعيل' : 'اختيارية'}</span>
                              </div>
                              <button class="btn outline small redText" type="button" data-del-req-doc="${doc.id}">حذف</button>
                            </div>
                          `).join('')
                        : `<div class="muted" style="padding:8px 0;">لا توجد وثائق مسجّلة لهذا النوع حاليًا.</div>`
                    }
                  </div>
                  <form id="docsPolicyAddForm" class="inline" style="gap:8px;flex-wrap:wrap;align-items:end;margin-top:12px;">
                    <label class="formlabel" style="margin:0;flex:1;min-width:220px;">إضافة وثيقة لهذا النوع *
                      <input name="label" required placeholder="مثال: نسخة من بطاقة التعريف الوطنية" />
                    </label>
                    <label class="checkbox" style="padding-bottom:8px;">
                      <input type="checkbox" name="mandatory" checked />
                      <span>وثيقة إلزامية</span>
                    </label>
                    <button class="btn primary small" type="submit">${ic('plus', 15)}<span>إضافة الوثيقة</span></button>
                  </form>
                `
                : `<div class="muted">لا توجد أنواع عقود معرفة بعد.</div>`
            }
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
                    ${((M.state.meta && M.state.meta.signing_rules) || [
                      { key: 'last', label: 'آخر تاريخ إمضاء' },
                      { key: 'first', label: 'أول تاريخ إمضاء' },
                      { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
                    ]).map((r) => `<option value="${esc(r.key)}" ${(data.signing_date_rule || 'last') === r.key ? 'selected' : ''}>${esc(r.label)}</option>`).join('')}
                  </select>
                </label>
                <button class="btn outline" type="submit">حفظ قاعدة الإمضاء</button>
              </form>
            </div>

            <div class="ce-card" id="settingsSecuritySection">
              <div class="ce-card-head">
                <h2>${ic('scales', 18)}<span>قفل الخمول والوصول المشفّر</span></h2>
                <span class="ce-tag ${!enc.configured ? 'warn' : !enc.unlocked ? 'warn' : 'ok'}">${!enc.configured ? 'غير مشفّر' : !enc.unlocked ? 'مقفول' : data.auto_managed ? 'مفتوح بمفتاح النظام' : 'مفتوح بعبارة مرور'}</span>
              </div>
              <p class="muted" style="font-size:12.5px;margin-bottom:10px;">برنامج مخصّص لمستخدم واحد على حاسوب واحد — تُقفل الجلسة تلقائيًا عند انتهاء مهلة عدم النشاط (الافتراضي: 15 دقيقة).</p>
              <form id="idleLockForm" class="inline" style="gap:8px;margin-bottom:12px;">
                <label class="formlabel" style="margin:0;flex:1;">القفل التلقائي عند عدم الاستخدام (دقائق، 0 = معطّل)
                  <input type="number" min="0" max="240" name="minutes" value="${esc(idleMins)}" />
                </label>
                <button class="btn outline small" type="submit" style="align-self:flex-end;">حفظ</button>
              </form>
              ${
                enc.configured && !data.auto_managed
                  ? `<div class="inline" style="gap:8px;flex-wrap:wrap;">
                      ${!enc.unlocked
                        ? `<button class="btn primary small" type="button" id="secUnlockEncBtn">فتح الخزنة بعبارة المرور</button>`
                        : `<button class="btn outline small" type="button" id="secLockEncBtn">قفل الآن</button>
                           <button class="btn outline small" type="button" id="secRotateEncBtn">تغيير عبارة المرور</button>`}
                    </div>
                    <div class="notice" style="margin-top:12px;">هذه البيانات محمية بعبارة مرور محلية؛ احتفظ بها لفتحها واستعادة نسخها الاحتياطية.</div>`
                  : enc.configured
                    ? `<div class="notice" style="margin-top:12px;">الخزنة محمية بمفتاح النظام التلقائي وتُقفل الجلسة تلقائيًا بعد انتهاء مهلة الخمول.</div>`
                    : `<div class="notice warm" style="margin-top:12px;">التشفير غير مهيّأ على قاعدة البيانات الحالية (وضع تطوير/نص واضح).</div>`
              }
            </div>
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
              <h2>${ic('doc', 18)}<span>مكتبة القوالب وتخصيصها</span></h2>
              <div class="inline" style="gap:8px;flex-wrap:wrap;">
                <button class="btn outline small" type="button" id="libGoModels">${ic('list', 15)}<span>إدارة نماذج العقود</span></button>
                <button class="btn primary small" type="button" id="libInstall">${ic('checkCircle', 15)}<span>إعادة تثبيت وتحقق</span></button>
              </div>
            </div>
            ${p.reconciliation ? `<p class="muted" style="margin-bottom:10px;">${esc(p.reconciliation)}</p>` : ''}
            <div class="notice" style="margin-bottom:14px;">
              <strong>كيف تعمل المكتبة:</strong>
              لكل نوع وثيقة <strong>قالب افتراضي</strong> يأتي مع البرنامج ولا يُعدَّل.
              يمكن لمكتبك أن يضيف <strong>قالب مكتب</strong> واحدًا: نزّل الأصل، عدّله في Word، ثم استورده،
              فيُستخدم مباشرة في الوثائق الجديدة. يتحقق البرنامج من الملف قبل تفعيله، وإن فشل الفحص يبقى القالب السابق كما هو.
              ويمكنك في أي وقت <strong>استعادة الافتراضي</strong> لنوع بعينه.
            </div>
            <div class="ce-kpis" style="margin-bottom:14px;">
              <div class="ce-kpi"><span>الأنواع المعروضة</span><strong>${p.observed_rows || 0}</strong></div>
              <div class="ce-kpi ok"><span>قوالب افتراضية متاحة</span><strong>${libRows.filter((r) => r.default_available).length}</strong></div>
              <div class="ce-kpi"><span>مخصّصة للمكتب</span><strong>${libRows.filter((r) => r.office_state === 'active').length}</strong></div>
              <div class="ce-kpi warn"><span>تالفة (تُستخدم الافتراضي)</span><strong>${libRows.filter((r) => r.office_state === 'damaged').length}</strong></div>
            </div>
            <div class="ce-table-wrap">
              <table class="ce-table">
                <thead><tr><th>المجموعة</th><th>نوع الوثيقة</th><th>الاستخدام الحالي</th><th>الإجراءات</th></tr></thead>
                <tbody>
                  ${libRows.map((r) => {
                    if (!r.default_available && r.office_state === undefined) {
                      return `
                      <tr>
                        <td class="muted">${esc(r.group)}</td>
                        <td><strong>${esc(r.label)}</strong>${r.note ? `<div class="muted" style="font-size:12px;">${esc(r.note)}</div>` : ''}</td>
                        <td><span class="ce-tag">لا قالب رسمي</span></td>
                        <td>—</td>
                      </tr>`;
                    }
                    let usage;
                    if (r.office_state === 'active') usage = { cls: 'ok', label: 'قالب المكتب' };
                    else if (r.office_state === 'damaged') usage = { cls: 'bad', label: 'قالب المكتب تالف — يُستخدم الافتراضي' };
                    else if (r.default_available) usage = { cls: '', label: 'القالب الافتراضي' };
                    else usage = { cls: 'bad', label: 'القالب الافتراضي غير متاح' };
                    const actions = [];
                    if (r.default_available) {
                      actions.push(`<button class="btn outline small" type="button" data-lib-dl-default="${esc(r.key)}">${ic('download', 14)}<span>تنزيل الافتراضي</span></button>`);
                    }
                    if (r.office_state === 'active') {
                      actions.push(`<button class="btn outline small" type="button" data-lib-dl-office="${esc(r.key)}">${ic('download', 14)}<span>تنزيل قالب المكتب</span></button>`);
                    }
                    if (r.default_available) {
                      actions.push(`<button class="btn primary small" type="button" data-lib-import="${esc(r.key)}">${ic('upload', 14)}<span>استيراد قالب معدّل</span></button>`);
                    }
                    if (r.office_state === 'active' || r.office_state === 'damaged') {
                      actions.push(`<button class="btn outline small" type="button" data-lib-restore="${esc(r.key)}">${ic('undo', 14)}<span>استعادة الافتراضي</span></button>`);
                    }
                    if (r.status === 'INSTALLED') {
                      actions.push(`<button class="btn outline small" type="button" data-tpl-report="${esc(r.key)}">فحص</button>`);
                    }
                    return `
                      <tr>
                        <td class="muted">${esc(r.group)}</td>
                        <td><strong>${esc(r.label)}</strong>${r.note ? `<div class="muted" style="font-size:12px;">${esc(r.note)}</div>` : ''}</td>
                        <td><span class="ce-tag ${usage.cls}">${esc(usage.label)}</span>${r.office_imported_at ? `<div class="muted" style="font-size:12px;">استيراد: ${shortDate(r.office_imported_at)}</div>` : ''}</td>
                        <td><div class="inline" style="gap:6px;flex-wrap:wrap;">${actions.join('')}</div></td>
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
        await M.views.settings(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    const copyBtn = root.querySelector('#licCopyDeviceBtn');
    if (copyBtn) {
      copyBtn.onclick = async () => {
        const code = lic.device_code || '';
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(code);
            toast('تم نسخ رمز الجهاز');
            return;
          }
        } catch (_err) {
          /* ignore clipboard denial */
        }
        toast(`رمز الجهاز: ${code}`);
      };
    }

    const copyFullBtn = root.querySelector('#licCopyDeviceIdBtn');
    if (copyFullBtn) {
      copyFullBtn.onclick = async () => {
        const devId = lic.device_id || '';
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(devId);
            toast('تم نسخ معرّف الجهاز الكامل');
            return;
          }
        } catch (_err) {
          /* ignore clipboard denial */
        }
        toast(`معرّف الجهاز: ${devId}`);
      };
    }

    const exportReqBtn = root.querySelector('#licExportReqBtn');
    if (exportReqBtn) {
      exportReqBtn.onclick = async () => {
        try {
          const code = lic.device_code || 'device';
          const dest = await CE.pickSaveFile({
            suggestedName: `matn-activation-request-${code}.json`,
            filter: 'طلب تفعيل مَتْن (*.json)',
          });
          if (dest === null) return;
          const res = await CE.call('export_activation_request', { dest_path: dest || '' });
          await CE.triggerStagedDownload(res && res.request_file && res.request_file.staged_rel);
          toast('تم تصدير ملف طلب التفعيل');
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const licPickBtn = root.querySelector('#licPickFileBtn');
    const licFileHint = root.querySelector('#licFileNameHint');
    if (licPickBtn) {
      licPickBtn.onclick = async () => {
        try {
          const picked = await CE.pickOpenFile({
            caption: 'اختر ملف الترخيص',
            accept: '.lic,.json,.dat,.txt',
            filter: 'ملفات الترخيص (*.lic *.json *.dat *.txt)',
          });
          if (!picked) return;
          if (licFileHint) licFileHint.textContent = `تم تحميل: ${picked.filename}`;
          const res = await CE.call('activate_license_file', { source_path: picked.source_path });
          if (M.state.meta) M.state.meta.license = res;
          toast('تم تفعيل ترخيص الجهاز بنجاح');
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const licForm = root.querySelector('#licActivateForm');
    if (licForm) {
      licForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const content = String(new FormData(ev.currentTarget).get('content') || '').trim();
        if (!content) {
          toast('اختر ملف ترخيص أو الصق محتواه أولًا', 'error');
          return;
        }
        try {
          const res = await CE.call('activate_license', { content });
          if (M.state.meta) M.state.meta.license = res;
          toast('تم تفعيل ترخيص الجهاز بنجاح');
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const licDeactBtn = root.querySelector('#licDeactivateBtn');
    if (licDeactBtn) {
      licDeactBtn.onclick = async () => {
        if (!window.confirm('هل تريد إلغاء تفعيل الترخيص على هذا الجهاز وإصدار وصل النقل؟')) return;
        try {
          // Pick the receipt destination FIRST: cancelling the dialog must
          // never deactivate the license.
          const dest = await CE.pickSaveFile({
            suggestedName: 'matn-transfer-receipt.json',
            filter: 'وصل نقل الترخيص (*.json)',
          });
          if (dest === null) return;
          const res = await CE.call('deactivate_license', { dest_path: dest || '' });
          await CE.triggerStagedDownload(res && res.receipt_file && res.receipt_file.staged_rel);
          if (M.state.meta) M.state.meta.license = await CE.call('license_status').catch(() => M.state.meta.license);
          toast('تم إلغاء تفعيل الترخيص وتنزيل وصل النقل');
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const dpSel = root.querySelector('#docsPolicyTypeSel');
    if (dpSel) {
      dpSel.onchange = async () => {
        M.state.selectedPolicyType = dpSel.value;
        M.state.settingsAnchor = 'docsPolicy';
        await M.views.settings(root);
      };
    }

    const dpEnforce = root.querySelector('#docsPolicyEnforceChk');
    if (dpEnforce && activePolicy) {
      dpEnforce.onchange = async () => {
        try {
          await CE.call('set_type_docs_policy', {
            type_label: activePolicy.type_label,
            enforce_before_index: dpEnforce.checked,
          });
          M.state.settingsAnchor = 'docsPolicy';
          toast(dpEnforce.checked ? `فُعّلت إلزامية الوثائق قبل الفهرسة لـ «${activePolicy.type_label}»` : `أُعيدت الوثائق إلى الوضع الاختياري لـ «${activePolicy.type_label}»`);
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    root.querySelectorAll('[data-del-req-doc]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          await CE.call('delete_required_document', { doc_id: Number(btn.dataset.delReqDoc) });
          M.state.settingsAnchor = 'docsPolicy';
          toast('حُذفت الوثيقة من قائمة النوع');
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    const dpAddForm = root.querySelector('#docsPolicyAddForm');
    if (dpAddForm && activePolicy) {
      dpAddForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(ev.currentTarget);
        const label = String(fd.get('label') || '').trim();
        const mandatory = fd.get('mandatory') === 'on';
        try {
          await CE.call('save_required_document', {
            type_label: activePolicy.type_label,
            label,
            mandatory,
          });
          M.state.settingsAnchor = 'docsPolicy';
          toast(`أُضيفت الوثيقة «${label}»`);
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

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
        await M.views.settings(root);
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
          await M.views.settings(root);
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
          const res = await CE.call('set_idle_lock', { minutes: mins });
          if (res && res.security) M.notifySecurity(res.security);
          toast(mins ? `تم ضبط القفل التلقائي على ${mins} دقيقة` : 'تم تعطيل القفل التلقائي');
          await M.views.settings(root);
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
                if (res.security) M.notifySecurity(res.security);
                toast('تم فتح الخزنة');
                close();
                await M.views.settings(root);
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
          const res = await CE.call('lock_encryption');
          if (res && res.security) M.notifySecurity(res.security);
          toast('تم قفل الخزنة');
          await M.views.settings(root);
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
                await M.views.settings(root);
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
          await M.views.settings(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    const setBkBtn = root.querySelector('#setOpenBackupBtn');
    if (setBkBtn) setBkBtn.onclick = () => features.openBackupModal();

    const libGoModels = root.querySelector('#libGoModels');
    if (libGoModels) libGoModels.onclick = () => M.navigate('models');

    const libInstall = root.querySelector('#libInstall');
    if (libInstall) {
      libInstall.onclick = async () => {
        try {
          await CE.call('install_library');
          toast('تم التحقق من القوالب وإعادة تثبيتها');
          M.state.settingsAnchor = 'library';
          await M.views.settings(root);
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

    // ---- مكتبة القوالب: Python يقرأ ويكتب الملفات بالمسار؛ JavaScript يختار ويعرض فقط.
    const libRowsByKey = Object.fromEntries(libRows.map((r) => [r.key, r]));
    const libLabel = (key) => (libRowsByKey[key] && libRowsByKey[key].label) || key;
    const refreshLibrary = async (anchor) => {
      if (anchor) M.state.settingsAnchor = 'library';
      await M.views.settings(root);
    };

    root.querySelectorAll('[data-lib-dl-default]').forEach((btn) => {
      btn.onclick = async () => {
        const key = btn.dataset.libDlDefault;
        try {
          const dest = await CE.pickSaveFile({
            suggestedName: `${libLabel(key)} - الأصلي.docx`,
            filter: 'مستند Word (*.docx)',
          });
          if (dest === null) return;
          const res = await CE.call('download_default_template', { key, dest_path: dest || '' });
          await CE.triggerStagedDownload(res && res.staged_rel);
          toast('تم تنزيل القالب الافتراضي');
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-lib-dl-office]').forEach((btn) => {
      btn.onclick = async () => {
        const key = btn.dataset.libDlOffice;
        try {
          const dest = await CE.pickSaveFile({
            suggestedName: `${libLabel(key)} - قالب المكتب.docx`,
            filter: 'مستند Word (*.docx)',
          });
          if (dest === null) return;
          const res = await CE.call('download_office_template', { key, dest_path: dest || '' });
          await CE.triggerStagedDownload(res && res.staged_rel);
          toast('تم تنزيل قالب المكتب');
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-lib-import]').forEach((btn) => {
      btn.onclick = async () => {
        const key = btn.dataset.libImport;
        try {
          const picked = await CE.pickOpenFile({
            caption: 'اختر القالب المعدّل',
            accept: '.docx',
            filter: 'مستند Word (*.docx)',
          });
          if (!picked) return;
          const res = await CE.call('import_office_template', { key, source_path: picked.source_path });
          const warn = (res && res.warnings && res.warnings.length) ? ` (${res.warnings.join('؛ ')})` : '';
          toast(`تم تفعيل قالب المكتب لـ«${libLabel(key)}»${warn}`);
          await refreshLibrary(true);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-lib-restore]').forEach((btn) => {
      btn.onclick = async () => {
        const key = btn.dataset.libRestore;
        if (!window.confirm(`استعادة القالب الافتراضي لـ«${libLabel(key)}»؟ سيُزال تخصيص هذا النوع فقط.`)) return;
        try {
          await CE.call('restore_default_template', { key });
          toast('تمت استعادة القالب الافتراضي');
          await refreshLibrary(true);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    if (M.state.settingsAnchor === 'library' || M.state.settingsAnchor === 'docsPolicy') {
      const targetId = M.state.settingsAnchor === 'library' ? '#settingsLibrarySection' : '#settingsDocsPolicySection';
      M.state.settingsAnchor = null;
      const anchorEl = root.querySelector(targetId);
      if (anchorEl && typeof anchorEl.scrollIntoView === 'function') {
        anchorEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  };
})();
