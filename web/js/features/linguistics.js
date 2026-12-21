(function (g) {
  'use strict';

  const { esc, toast, openModal } = g.UI;
  const CE = g.CE;
  const mods = g.MatnFeatureModules || (g.MatnFeatureModules = {});

  mods.openGrammarModal = function openGrammarModal(ctx) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
    const roles = getState().meta.grammar_roles || [];
    const clauses = (getState().depotDetail && getState().depotDetail.clauses) || [];
    openModal({
      title: 'الصياغة القانونية العربية والتفقيط',
      icon: 'scales',
      wide: true,
      bodyHtml: `
        <div class="subtab">
          <button type="button" class="on" data-gtab="inflect">تصريف الصفات والإعراب</button>
          <button type="button" data-gtab="tafqeet">تحويل الأرقام والمبالغ والتواريخ</button>
        </div>
        <div id="gtabInflect">
          <div class="ce-form-grid">
            <label class="formlabel">الصفة القانونية<select id="grRole">${roles.map((r) => `<option value="${esc(r.key)}">${esc(r.label)}</option>`).join('')}</select></label>
            <label class="formlabel">النوع<select id="grGender"><option value="m">مذكر</option><option value="f">مؤنث</option></select></label>
            <label class="formlabel">العدد<select id="grCount"><option value="singular">مفرد</option><option value="dual">مثنى</option><option value="plural">جمع</option></select></label>
            <label class="formlabel">الحالة الإعرابية<select id="grCase"><option value="nom">مرفوع</option><option value="acc">منصوب / مجرور</option></select></label>
          </div>
          <label class="checkbox" style="margin-top:6px;"><input type="checkbox" id="grDef" checked /><span>معرّف بـ «ال»</span></label>
          <div class="gram-preview" id="grPreview">—</div>
          <div class="inline" style="gap:8px;flex-wrap:wrap;">
            <button class="btn outline small" type="button" id="grCopyWord">نسخ الكلمة</button>
            <button class="btn outline small" type="button" id="grCopyPhrase">نسخ العبارة الكاملة</button>
            ${clauses.length ? `<button class="btn primary small" type="button" id="grInsertClause">إدراج في البند النشط</button>` : ''}
          </div>
        </div>
        <div id="gtabTafqeet" hidden>
          <div class="ce-form-grid">
            <label class="formlabel">نوع التحويل<select id="tfKind"><option value="amount">مبلغ مالي (دج)</option><option value="number">عدد</option><option value="area">مساحة (متر مربع)</option><option value="date">تاريخ (YYYY-MM-DD أو DD/MM/YYYY)</option></select></label>
            <label class="formlabel">القيمة<input id="tfValue" placeholder="مثال: 2500000" dir="ltr" /></label>
            <label class="formlabel">الإعراب<select id="tfCase"><option value="nom">مرفوع (ثلاثون)</option><option value="gen">مجرور أو منصوب (ثلاثين)</option></select></label>
          </div>
          <div class="gram-preview" id="tfPreview">—</div>
          <div class="inline" style="gap:8px;">
            <button class="btn outline small" type="button" id="tfCopy">نسخ النتيجة</button>
            <button class="btn outline small" type="button" id="tfClear">مسح</button>
          </div>
        </div>
      `,
      footHtml: `<button class="btn outline" type="button" data-close-dlg>إغلاق</button>`,
      onMount(content, { setError, close }) {
        let last = { word: '', phrase: '' };
        const updateGr = async () => {
          try {
            last = await CE.call('grammar_compute', {
              role_key: content.querySelector('#grRole').value,
              gender: content.querySelector('#grGender').value,
              count: content.querySelector('#grCount').value,
              grammatical_case: content.querySelector('#grCase').value,
              definite: content.querySelector('#grDef').checked,
            });
            content.querySelector('#grPreview').textContent = `${last.phrase}  (${last.word})`;
          } catch (err) {
            setError(err.message);
          }
        };
        ['#grRole', '#grGender', '#grCount', '#grCase', '#grDef'].forEach((s) => {
          content.querySelector(s).onchange = updateGr;
        });
        updateGr();

        content.querySelectorAll('[data-gtab]').forEach((b) => {
          b.onclick = () => {
            content.querySelectorAll('[data-gtab]').forEach((x) => x.classList.remove('on'));
            b.classList.add('on');
            content.querySelector('#gtabInflect').hidden = b.dataset.gtab !== 'inflect';
            content.querySelector('#gtabTafqeet').hidden = b.dataset.gtab !== 'tafqeet';
          };
        });
        content.querySelector('#grCopyWord').onclick = () => { navigator.clipboard?.writeText(last.word); toast('تم نسخ الكلمة'); };
        content.querySelector('#grCopyPhrase').onclick = () => { navigator.clipboard?.writeText(last.phrase); toast('تم نسخ العبارة'); };
        const ins = content.querySelector('#grInsertClause');
        if (ins) {
          ins.onclick = async () => {
            try {
              const pos = getState().activeClausePos || 0;
              const cl = clauses[pos];
              if (!cl) return;
              await CE.call('clause_update', {
                depot_id: getState().depotId,
                pos,
                body: `${cl.body} ${last.phrase}`.trim(),
              });
              getState().dirtyMd = false;
              toast('تم إدراج الصياغة في البند');
              close();
              await refresh();
            } catch (err) {
              setError(err.message);
            }
          };
        }
        let tfTimer;
        let tfSequence = 0;
        const updateTafqeet = () => {
          clearTimeout(tfTimer);
          const sequence = ++tfSequence;
          const value = content.querySelector('#tfValue').value.trim();
          const preview = content.querySelector('#tfPreview');
          setError('');
          if (!value) { preview.textContent = '—'; return; }
          preview.textContent = 'جارٍ التحويل…';
          tfTimer = setTimeout(async () => {
            try {
              const r = await CE.call('tafqeet', {
                kind: content.querySelector('#tfKind').value,
                value,
                grammatical_case: content.querySelector('#tfCase').value,
              });
              if (sequence === tfSequence) preview.textContent = r.text;
            } catch (err) {
              if (sequence !== tfSequence) return;
              preview.textContent = '—';
              setError(err.message);
            }
          }, 250);
        };
        content.querySelector('#tfValue').addEventListener('input', updateTafqeet);
        content.querySelector('#tfKind').addEventListener('change', updateTafqeet);
        content.querySelector('#tfCase').addEventListener('change', updateTafqeet);
        content.querySelector('#tfClear').onclick = () => {
          content.querySelector('#tfValue').value = '';
          updateTafqeet();
        };
        content.querySelector('#tfCopy').onclick = () => {
          const t = content.querySelector('#tfPreview').textContent;
          if (t && t !== '—' && t !== 'جارٍ التحويل…') { navigator.clipboard?.writeText(t); toast('تم نسخ التفقيط'); }
        };
      },
    });
  };

  mods.openLinguistModal = async function openLinguistModal(ctx) {
    const refresh = () => ctx.refreshEditor();
    const getState = () => ctx.state;
    const report = await CE.call('linguist_analyze', { depot_id: getState().depotId });
    const frozen = !!(getState().depotDetail.draft && getState().depotDetail.draft.frozen);
    openModal({
      title: 'المساعد اللغوي المحلي (حتمي — بدون AI)',
      icon: 'scales',
      wide: true,
      bodyHtml: report.count
        ? `
          <p class="explain">رُصدت <strong>${report.count}</strong> ملاحظة (${report.applicable_count} قابلة للتطبيق، ${report.sensitive_count} في بنود حساسة). لا يُطبَّق أي تعديل تلقائيًا.</p>
          <div id="lingList">
            ${report.suggestions.map((s) => `
              <div class="sugg-card ${s.sensitive ? 'sensitive' : ''}">
                <div class="sugg-head">
                  <strong>${esc(s.title)}</strong>
                  <span class="ce-tag ${s.sensitive ? 'warn' : 'ok'}">البند ${s.clause_pos + 1}${s.sensitive ? ' · حساس' : ''}</span>
                </div>
                <div class="muted">${esc(s.reason)}</div>
                ${s.applicable && !frozen ? `
                  <label class="checkbox" style="margin-top:8px;">
                    <input type="checkbox" data-ling-pick="${esc(s.id)}" data-ling-sens="${s.sensitive ? '1' : '0'}" />
                    <span>اختيار هذا الاقتراح للتطبيق</span>
                  </label>
                ` : ''}
              </div>
            `).join('')}
          </div>
          ${report.sensitive_count && !frozen ? `
            <label class="sens-confirm">
              <input type="checkbox" id="lingConfirmSens" />
              <span>أؤكد مراجعتي للتعديلات المقترحة على البنود الحساسة (أسماء، مبالغ، تواريخ، مساحات).</span>
            </label>
          ` : ''}
        `
        : `<div class="notice">لا توجد ملاحظات ترقيم أو تكرار أو مطابقة في المسوّدة الحالية.</div>`,
      footHtml: `
        ${report.applicable_count && !frozen ? `<button class="btn primary" type="button" id="lingApplyBtn">تطبيق المحدد</button>` : ''}
        <button class="btn outline" type="button" data-close-dlg>إغلاق</button>
      `,
      onMount(content, { setError, close }) {
        const btn = content.querySelector('#lingApplyBtn');
        if (btn) {
          btn.onclick = async () => {
            const ids = Array.from(content.querySelectorAll('[data-ling-pick]:checked')).map((el) => el.dataset.lingPick);
            if (!ids.length) {
              setError('اختر اقتراحًا واحدًا على الأقل');
              return;
            }
            const confirmed = !!(content.querySelector('#lingConfirmSens') && content.querySelector('#lingConfirmSens').checked);
            try {
              const res = await CE.call('linguist_apply', {
                depot_id: getState().depotId,
                suggestion_ids: ids,
                confirmed_sensitive: confirmed,
              });
              getState().dirtyMd = false;
              toast(`تم تطبيق ${res.applied} اقتراحات وحفظ لقطة إصدار`);
              close();
              await refresh();
            } catch (err) {
              setError(err.message);
            }
          };
        }
      },
    });
  };
})(globalThis);
