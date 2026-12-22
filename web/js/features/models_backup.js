(function (g) {
  'use strict';

  const { esc, fmtBytes, toast, openModal, downloadBase64, savedFileMessage, fileToBase64 } = g.UI;
  const ic = g.ic;
  const CE = g.CE;
  const mods = g.MatnFeatureModules || (g.MatnFeatureModules = {});

  mods.triggerDocxImport = function triggerDocxImport() {
    document.getElementById('ceDocxImportInput').click();
  };

  mods.handleDocxImportFile = async function handleDocxImportFile(ctx, file) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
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
  };

  mods.openSaveModelModal = async function openSaveModelModal(ctx, onSaved) {
    const getState = () => ctx.state;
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
  };

  mods.openModelEditorModal = async function openModelEditorModal(ctx, modele, onSaved) {
    const getState = () => ctx.state;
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
  };

  mods.openClauseLibraryModal = async function openClauseLibraryModal(ctx) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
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
  };

  mods.openBackupModal = function openBackupModal(ctx) {
    const getState = () => ctx.state;
    openModal({
      title: 'النسخ الاحتياطي وتصدير سجل التدقيق',
      icon: 'save',
      bodyHtml: `
        <p class="explain">تُنشأ النسخة مباشرةً من محرك Python (<code>engine.backup()</code>) وتشمل قاعدة البيانات والخزنة وبصمة التحقق SHA-256.</p>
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
            const saved = await downloadBase64(res.content_b64, res.filename, res.mime);
            if (saved.canceled) return;
            const label = res.info && res.info.warning
              ? res.info.warning
              : `تم حفظ النسخة الاحتياطية (${fmtBytes(res.bytes)})`;
            toast(savedFileMessage(saved, label), res.info && res.info.warning ? 'error' : undefined);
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
            const saved = await downloadBase64(res.content_b64, res.filename, res.mime);
            if (saved.canceled) return;
            toast(savedFileMessage(saved, 'تم حفظ سجل التدقيق'));
          } catch (err) {
            setError(err.message);
          }
        };
      },
    });
  };

  mods.handleBackupVerifyFile = async function handleBackupVerifyFile(file) {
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
  };
})(globalThis);
