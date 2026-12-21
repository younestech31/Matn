(function () {
  'use strict';

  const { esc } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;
  const parts = M.editorParts || (M.editorParts = {});

  parts.ensureDepotList = async function ensureDepotList() {
    const res = await CE.call('search_depots', { limit: 200 });
    M.state.depots = res.rows || [];
    if (!M.state.depotId && M.state.depots.length) {
      const withDraft = M.state.depots.find((d) => ['DRAFTED', 'APPROVED', 'INDEXED', 'EXPORTED'].includes(d.state));
      M.state.depotId = (withDraft || M.state.depots[0]).id;
    }
  };

  // Every tafqeet filter in a contract body is rendered by Python as words + digits.
  // The UI only asks the engine (`tafqeet`) — it never re-implements the wording.
  parts.tafqeetKindForFilter = function tafqeetKindForFilter(filter) {
    const name = String(filter || '').split('=')[0].trim();
    if (['letters', 'amount_letters', 'amount_words_with_digits'].includes(name)) return 'amount';
    if (['date_ar', 'date_letters', 'date_words_with_digits'].includes(name)) return 'date';
    if (name === 'year_letters') return 'year';
    if (['area', 'area_letters', 'area_words_with_digits'].includes(name)) return 'area';
    if (['number_letters', 'number_words_with_digits'].includes(name)) return 'number';
    return '';
  };

  parts.renderClauseBodyWithChips = function renderClauseBodyWithChips(body, varValueMap) {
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
          const filterKind = parts.tafqeetKindForFilter(filter);
          out += `<button type="button" class="${cls}" data-chip-var="${esc(name)}" ${filterKind ? `data-amount-chip="${esc(name)}" data-amount-filter="${esc(rawName)}" data-tafqeet-kind="${filterKind}"` : ''} title="${esc(rawName)}">${esc(filterKind && val ? 'جارٍ التفقيط…' : (val || rawName))}</button>`;
        }
      }
      last = re.lastIndex;
    }
    out += esc(body.slice(last));
    return out;
  };

  parts.renderEditorCenter = function renderEditorCenter(detail, excluded, varValueMap, isFrozen, clauseMeta) {
    const state = M.state;
    const depot = detail.depot;
    const acte = detail.acte;
    const draft = detail.draft;
    const clauses = detail.clauses || [];
    const meta = clauseMeta || {};

    if (state.editorMode === 'lifecycle') {
      return parts.renderLifecycleWorkspace(detail);
    }

    const refBadge = acte
      ? `فهرس: ${esc(acte.repertoire)}`
      : `إيداع #${esc(depot.ref_no)}/${esc(depot.year)} (قبل الفهرسة)`;

    if (!draft) {
      const dc = detail.docs_completeness || {};
      return `
        <div class="paper" style="min-height:auto;zoom:${state.zoom};">
          <div class="paperTitle">بدء صياغة المسوّدة</div>
          <div class="ornament">◆</div>
          <p class="explain" style="text-align:center;">
            الملف <strong>#${depot.ref_no}</strong> (${esc(depot.party1)}${depot.party2 ? ' × ' + esc(depot.party2) : ''}).
            اختر <strong>نموذج عقد</strong> جاهز أو ابدأ مسوّدة فارغة مباشرة بصيغة <code># بند</code> و<code>[اسم المتغير]</code> — لا تُشترط الفهرسة المسبقة للتحرير.
          </p>
          ${detail.missing_documents.length ? `<div class="notice" style="margin-top:14px;">حالة الوثائق: <strong>${esc(dc.label || 'لا توجد وثائق مرفقة')}</strong> — ${dc.docs_enforced ? 'إرفاق الوثائق الإلزامية مطلوب قبل الفهرسة، ولا يمنع بدء التحرير الآن.' : 'رفع الوثائق اختياري، ويمكنك بدء التحرير فورًا وإضافة المرفقات في أي وقت.'}</div>` : ''}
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
                const bodyHtml = parts.renderClauseBodyWithChips(c.body, varValueMap);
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
  };
})();
