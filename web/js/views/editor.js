(function () {
  'use strict';

  const { esc, fmtBytes, shortDate, toast, openModal, downloadBase64 } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  async function ensureDepotList() {
    const res = await CE.call('search_depots', { limit: 200 });
    M.state.depots = res.rows || [];
    if (!M.state.depotId && M.state.depots.length) {
      const withDraft = M.state.depots.find((d) => ['DRAFTED', 'APPROVED', 'INDEXED', 'EXPORTED'].includes(d.state));
      M.state.depotId = (withDraft || M.state.depots[0]).id;
    }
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

  function renderEditorCenter(detail, excluded, varValueMap, isFrozen, clauseMeta) {
    const state = M.state;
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

  function bindEditorEvents(root, detail, isFrozen) {
    const state = M.state;
    const features = M.getFeatures();
    const bindClick = (selId, fn) => { const el = root.querySelector(selId); if (el) el.onclick = fn; };
    const sel = root.querySelector('#activeDepotSel');
    if (sel) sel.onchange = () => M.navigate('editor', sel.value);

    root.querySelectorAll('[data-mode]').forEach((btn) => {
      btn.onclick = () => {
        state.editorMode = btn.dataset.mode;
        M.views.editor(root);
      };
    });

    root.querySelectorAll('[data-ltab]').forEach((btn) => {
      btn.onclick = () => {
        state.leftTab = btn.dataset.ltab;
        M.views.editor(root);
      };
    });

    const zOut = root.querySelector('#zOut');
    const zIn = root.querySelector('#zIn');
    const zReset = root.querySelector('#zReset');
    if (zOut) zOut.onclick = () => { state.zoom = Math.max(0.75, +(state.zoom - 0.1).toFixed(2)); M.views.editor(root); };
    if (zIn) zIn.onclick = () => { state.zoom = Math.min(1.4, +(state.zoom + 0.1).toFixed(2)); M.views.editor(root); };
    if (zReset) zReset.onclick = () => { state.zoom = 1; M.views.editor(root); };

    const searchIn = root.querySelector('#varSearchInput');
    if (searchIn) {
      searchIn.oninput = () => {
        state.varSearch = searchIn.value;
        const pos = searchIn.selectionStart;
        M.views.editor(root).then(() => {
          const next = document.getElementById('varSearchInput');
          if (next) { next.focus(); next.setSelectionRange(pos, pos); }
        });
      };
    }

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
          await M.views.editor(root);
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
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    root.querySelectorAll('[data-chip-var]').forEach((chip) => {
      chip.onclick = () => {
        state.leftTab = 'vars';
        state.varSearch = '';
        M.views.editor(root).then(() => {
          const target = root.querySelector(`[data-var-input="${CSS.escape(chip.dataset.chipVar)}"]`);
          if (target) { target.scrollIntoView({ block: 'center', behavior: 'smooth' }); target.focus(); target.select(); }
        });
      };
    });

    root.querySelectorAll('[data-goto-clause]').forEach((btn) => {
      btn.onclick = () => {
        state.activeClausePos = Number(btn.dataset.gotoClause);
        state.editorMode = 'paper';
        M.views.editor(root).then(() => {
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
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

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
                await M.views.editor(root);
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
          await M.views.editor(root);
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
          await M.views.editor(root);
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
                  await M.views.editor(root);
                } catch (err) {
                  setError(err.message);
                }
              };
            });
          },
        });
      };
    });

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
          await M.views.editor(root);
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
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    bindClick('#goModelsFromStart', () => M.navigate('models'));
    root.querySelectorAll('[data-start-modele]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          await CE.call('start_draft', { depot_id: state.depotId, modele_id: Number(btn.dataset.startModele) });
          state.editorMode = 'paper';
          toast('تم إنشاء المسوّدة من النموذج');
          await M.views.editor(root);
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
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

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
        await M.views.editor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };
    bindClick('#btnDownloadWorkingCopy', downloadWorkingCopyHandler);
    bindClick('#railWorkingCopyBtn', downloadWorkingCopyHandler);
    bindClick('#lcWorkingCopyBtn', downloadWorkingCopyHandler);

    const openSigningDatesHandler = () => M.modals.openSigningDatesModal(detail);
    bindClick('#btnSigningDates', openSigningDatesHandler);
    bindClick('#toolSigningDates', openSigningDatesHandler);
    bindClick('#railSigningDatesBtn', openSigningDatesHandler);
    bindClick('#lcSigningDatesBtn', openSigningDatesHandler);

    const indexHandler = async () => {
      try {
        await CE.call('index_acte', { depot_id: state.depotId });
        toast('تمت فهرسة العقد وتسجيله في سلسلة الترقيم');
        await M.views.editor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    };
    const btnIndexNow = root.querySelector('#btnIndexNow');
    if (btnIndexNow) btnIndexNow.onclick = indexHandler;
    const lcIndexBtn = root.querySelector('#lcIndexBtn');
    if (lcIndexBtn) lcIndexBtn.onclick = indexHandler;

    const goLc = root.querySelector('#goLifecycleFromPaper');
    if (goLc) goLc.onclick = () => { state.editorMode = 'lifecycle'; M.views.editor(root); };

    const approveHandler = () => M.modals.openApproveModal(detail);
    const approveBtn = root.querySelector('#btnApprove');
    if (approveBtn) approveBtn.onclick = approveHandler;

    const newRevHandler = () => M.modals.openReasonModal('فتح مراجعة جديدة (-R)', 'سبب فتح الإصدار الجديد (مطلوب للتدقيق)', async (reason) => {
      await CE.call('open_new_revision', { depot_id: state.depotId, reason });
      toast('تم فتح إصدار جديد للمسوّدة');
      await M.views.editor(root);
    });
    const newRevBtn = root.querySelector('#btnNewRev');
    if (newRevBtn) newRevBtn.onclick = newRevHandler;
    const bannerRev = root.querySelector('#bannerNewRev');
    if (bannerRev) bannerRev.onclick = newRevHandler;

    const topExport = root.querySelector('#btnExportDocx');
    if (topExport) topExport.onclick = () => M.modals.openExportModal(detail);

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
          await M.views.editor(root);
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
          await M.views.editor(root);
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
          await M.views.editor(root);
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
          await M.views.editor(root);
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
    if (lcRegBtn) lcRegBtn.onclick = () => M.modals.openIntegrationModal('registration');
    const lcPubBtn = root.querySelector('#lcPubBtn');
    if (lcPubBtn) lcPubBtn.onclick = () => M.modals.openIntegrationModal('publication');
    const lcDelivBtn = root.querySelector('#lcDelivBtn');
    if (lcDelivBtn) lcDelivBtn.onclick = () => M.modals.openDeliveryModal();
    const lcArchBtn = root.querySelector('#lcArchBtn');
    if (lcArchBtn) lcArchBtn.onclick = async () => {
      try {
        await CE.call('archive_package', { depot_id: state.depotId });
        toast('تم إنشاء حزمة الأرشيف وتوثيق بصمتها');
        await M.views.editor(root);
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
          await M.views.editor(root);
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
        await M.views.editor(root);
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

    bindClick('#toolSource', () => { state.editorMode = 'markdown'; M.views.editor(root); });
    bindClick('#toolParties', () => features.openPartiesModal());
    bindClick('#toolGrammar', () => features.openGrammarModal());
    bindClick('#toolLinguist', () => features.openLinguistModal());
    bindClick('#toolImportDocx', () => features.triggerDocxImport());
    bindClick('#toolClauseLib', () => features.openClauseLibraryModal());
    bindClick('#toolSaveModel', () => features.openSaveModelModal());
    bindClick('#toolGoModels', () => M.navigate('models'));
    bindClick('#toolBackup', () => features.openBackupModal());
    bindClick('#toolLifecycle', () => { state.editorMode = 'lifecycle'; M.views.editor(root); });
    bindClick('#toolSnapshots', () => M.modals.openSnapshotsModal(detail));
    bindClick('#toolRevisions', () => M.modals.openRevisionsModal(detail));
    bindClick('#toolPreviewReport', () => M.modals.openPreviewReportModal());
    bindClick('#toolFollowup', () => M.modals.openFollowupModal(state.depotId));
    bindClick('#toolTimeline', () => M.modals.openTimelineModal(detail));
    bindClick('#railBackReception', () => M.navigate('reception'));
    bindClick('#railHelpBtn', () => M.modals.openAuthoringHelpModal());
  }

  M.views.editor = async function renderEditor(root) {
    const state = M.state;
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
  };
})();
