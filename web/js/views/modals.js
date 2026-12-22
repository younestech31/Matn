(function () {
  'use strict';

  const { esc, fmtBytes, shortDate, toast, openModal, downloadBase64, savedFileMessage } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  async function refreshEditor() {
    if (typeof M.views.editor === 'function') {
      await M.views.editor(document.getElementById('screenRoot'));
    }
  }

  async function openNewDepotModal() {
    try {
      const security = await CE.call('security_status');
      if (security.locked) {
        openModal({
          title: 'فتح البيانات المشفّرة سابقًا', icon: 'scales',
          bodyHtml: `<p class="explain">البيانات مشفّرة من إعداد سابق والخزنة مقفلة؛ افتحها بعبارة المرور للمتابعة.</p><p class="muted">التشفير يحمي الخزنة والأعمدة المصنّفة، لكنه لا يشفّر ملف SQLite كاملًا؛ فعّل تشفير القرص أيضًا.</p>`,
          footHtml: `<button class="btn primary" type="button" id="goVaultSettings">إعدادات الأمان</button><button class="btn outline" type="button" data-close-dlg>إلغاء</button>`,
          onMount(content, { close }) {
            content.querySelector('#goVaultSettings').onclick = () => { close(); M.navigate('settings'); };
          },
        });
        return;
      }
    } catch (err) { toast(err.message, 'error'); return; }
    const types = (M.state.meta && M.state.meta.act_types) || ['بيع عقار'];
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
            await M.navigate('editor', res.depot_id);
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
    const d = detail || M.state.depotDetail || {};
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
              const res = await CE.call('download_working_copy', { depot_id: M.state.depotId, template_key: 'acte' });
              if (!res.download || !res.download.content_b64) {
                throw new Error('لم يُرجع المحرك ملف نسخة العمل');
              }
              const saved = await downloadBase64(res.download.content_b64, res.download.filename, res.download.mime);
              if (saved.canceled) return;
              close();
              toast(savedFileMessage(saved, 'تم حفظ نسخة العمل المطابقة'));
              await refreshEditor();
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
              depot_id: M.state.depotId,
              signer: String(fd.get('signer') || 'local'),
              notes: String(fd.get('notes') || ''),
            });
            close();
            toast('تم اعتماد النسخة الموقّعة وتجميد المسوّدة ببصمة SHA-256');
            await refreshEditor();
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openSigningDatesModal(detail) {
    const d = detail || M.state.depotDetail || {};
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
        const rules = (M.state.meta && M.state.meta.signing_rules) || [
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
                depot_id: M.state.depotId,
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
              await refreshEditor();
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
              const res = await CE.call('export_document', { depot_id: M.state.depotId, template_key: btn.dataset.expKey });
              const dl = await CE.call('download_file', { generated_id: res.file.id });
              const saved = await downloadBase64(dl.content_b64, dl.filename, dl.mime);
              if (saved.canceled) return;
              toast(savedFileMessage(saved, `تم تصدير الملف: \u200E${dl.filename}`));
              close();
              await refreshEditor();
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
                depot_id: M.state.depotId,
                ref_no: fd.get('ref_no'),
                ref_date: fd.get('ref_date'),
                office_name: fd.get('office_name'),
                tax: Number(fd.get('tax') || 0),
                note: fd.get('note'),
              });
            } else {
              await CE.call('record_publication', {
                depot_id: M.state.depotId,
                ref_no: fd.get('ref_no'),
                ref_date: fd.get('ref_date'),
                conservancy: fd.get('office_name'),
                tax: Number(fd.get('tax') || 0),
                note: fd.get('note'),
              });
            }
            close();
            toast('تم تسجيل المرجع بنجاح');
            await refreshEditor();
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
              depot_id: M.state.depotId,
              doc_kind: fd.get('doc_kind'),
              recipient: fd.get('recipient'),
              ref_no: fd.get('ref_no'),
              note: fd.get('note'),
            });
            close();
            toast('تم تسجيل التسليم');
            await refreshEditor();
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
            if (M.state.screen === 'editor') await refreshEditor();
            if (M.state.screen === 'reception' && typeof M.views.reception === 'function') {
              await M.views.reception(document.getElementById('screenRoot'));
            }
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  }

  function openSnapshotsModal(detail) {
    const features = M.getFeatures();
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
              await CE.call('restore_snapshot', { depot_id: M.state.depotId, revision: Number(btn.dataset.restoreSnap) });
              M.state.dirtyMd = false;
              close();
              toast('تمت استعادة اللقطة كإصدار جديد');
              await refreshEditor();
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
      const rep = await CE.call('template_report_for_depot', { depot_id: M.state.depotId, template_key: 'acte' });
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

  Object.assign(M.modals, {
    openNewDepotModal,
    openReasonModal,
    openApproveModal,
    openSigningDatesModal,
    openExportModal,
    openIntegrationModal,
    openDeliveryModal,
    openFollowupModal,
    openSnapshotsModal,
    openRevisionsModal,
    openPreviewReportModal,
    openTimelineModal,
    openAuthoringHelpModal,
  });
})();
