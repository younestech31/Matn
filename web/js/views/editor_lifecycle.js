(function () {
  'use strict';

  const { esc, fmtBytes, shortDate } = globalThis.UI;
  const ic = globalThis.ic;
  const M = globalThis.MatnUI;
  const parts = M.editorParts || (M.editorParts = {});

  parts.renderLifecycleWorkspace = function renderLifecycleWorkspace(detail) {
    const depot = detail.depot;
    const draft = detail.draft;
    const states = M.state.meta.states;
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
    const dc = detail.docs_completeness || {};
    const dcCls = dc.blocking ? 'bad' : dc.status === 'user_confirmed' ? 'ok' : dc.status === 'has_attachments' ? 'gold' : '';
    const lic = (M.state.meta && M.state.meta.license) || {};
    const licenseBlocked = !!(lic.enforced && !lic.licensed);

    return `
      <div style="max-width:960px;margin:0 auto;">
        <div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('listCheck', 18)}<span>مسار دورة الحياة (${states.length} مراحل محروسة)</span></h2>
            <div class="inline" style="gap:6px;">
              <span class="ce-tag ${depot.is_approved ? 'ok' : ''}">${depot.is_approved ? 'معتمد' : 'غير معتمد'}</span>
              <span class="ce-tag ${depot.is_indexed ? 'ok' : 'gold'}">${depot.is_indexed ? 'مفهرس' : 'غير مفهرس'}</span>
              <span class="ce-tag ${M.stateTagClass(depot.state)}">${esc(detail.state_label)}</span>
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
            <h2>${ic('folder', 18)}<span>ملف الوثائق والمرفقات (${dc.docs_enforced ? 'إلزامي قبل الفهرسة' : 'اختياري'})</span></h2>
            <div class="inline" style="gap:8px;flex-wrap:wrap;">
              <span class="ce-tag ${dcCls}" id="docsCompletenessTag">${esc(dc.label || 'لا توجد وثائق مرفقة')}</span>
              ${dc.docs_enforced ? `<span class="ce-tag ${dc.blocking ? 'bad' : 'ok'}">${dc.blocking ? 'وثائق إلزامية ناقصة' : 'مكتمل للفهرسة'}</span>` : ''}
              <button class="btn outline small" type="button" id="btnToggleDocsComplete">${dc.user_confirmed ? 'إلغاء تأكيد الاكتمال' : 'تأكيد اكتمال الملف'}</button>
            </div>
          </div>
          <p class="explain" style="margin-bottom:10px;">
            ${
              dc.docs_enforced
                ? 'تم تفعيل إلزامية الوثائق لهذا النوع من العقود من الإعدادات: لا يمنع بدء التحرير، لكنه يشترط إرفاق الوثائق الإلزامية قبل فهرسة العقد في السجل الرسمي.'
                : 'رفع الوثائق اختياري ولا يمنع بدء التحرير أو الاعتماد أو الفهرسة؛ يمكنك إضافة مرفق واحد أو عدة مرفقات في أي وقت.'
            }
          </p>
          ${dc.blocking ? `<div class="notice warm" style="margin-bottom:10px;">وثائق إلزامية مطلوبة قبل الفهرسة: <strong>${(dc.missing_documents || []).map(esc).join('، ')}</strong></div>` : ''}
          ${
            docs.length
              ? docs.map((d) => `
                  <div class="ce-doc-row">
                    <div>
                      <strong>${esc(d.label)}</strong>
                      <div class="muted">${d.stored_uuid ? `مرفق: ${esc(d.original_name)} (${fmtBytes(d.bytes)})` : `بلا مرفق حاليًا (${dc.docs_enforced ? 'مطلوب قبل الفهرسة' : 'اختياري'})`}</div>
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
                    <div class="muted">${depot.is_approved ? (dc.blocking ? 'المسوّدة معتمدة لكن الفهرسة مقيّدة لحين استكمال الوثائق الإلزامية لهذا النوع.' : 'المسوّدة معتمدة وموقّعة — جاهز لتعيين رقم الفهرس وتاريخ العقد.') : 'مقفل حتى اعتماد المسوّدة وتوقيعها أولًا (قاعدة العمل: الاعتماد قبل الفهرسة).'}</div>
                  </div>
                  <button class="btn ${depot.is_approved && !dc.blocking ? 'primary' : 'outline'} small" type="button" id="lcIndexBtn" ${!depot.is_approved ? 'disabled title="اعتمد المسوّدة أولًا"' : ''}>فهرسة العقد في السجل</button>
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
            licenseBlocked
              ? `<div class="notice warm" style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
                  <span>التصدير الرسمي وإصدار PDF ووصولات التسليم وحزم الأرشيف مقيّدة حتى تفعيل ترخيص هذا الجهاز.</span>
                  <button class="btn outline small" type="button" id="lcGoLicenseSettings">تفعيل الترخيص من الإعدادات</button>
                </div>`
              : ''
          }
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
  };
})();
