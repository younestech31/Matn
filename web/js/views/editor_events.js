(function () {
  'use strict';

  const { esc, fmtBytes, shortDate, toast, openModal } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;
  const parts = M.editorParts || (M.editorParts = {});

  parts.bindEditorEvents = function bindEditorEvents(root, detail, isFrozen) {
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
    let previewTimer;
    let previewSequence = 0;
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
      let timer;
      let sequence = 0;
      const update = () => {
        clearTimeout(timer);
        const current = ++sequence;
        const value = inp.value.trim();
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
      let timer;
      let sequence = 0;
      const update = () => {
        clearTimeout(timer);
        const current = ++sequence;
        const value = inp.value.trim();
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
      let legacyTimer;
      let legacySequence = 0;
      inp.addEventListener('input', () => {
        const name = inp.dataset.varInput;
        if (!visibleAmountInputs.has(name) && hiddenAmountNames.has(name)) {
          clearTimeout(legacyTimer);
          const sequence = ++legacySequence;
          const value = inp.value.trim();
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
                await CE.call('insert_variable', {
                  depot_id: state.depotId,
                  pos: cl.position,
                  name,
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

    bindClick('#btnPrintA4', () => toast('الطباعة والإخراج المعتمد يتمان عبر تصدير Word / PDF من محرك مَتْن'));
    bindClick('#btnAddClause', () => features.openClauseModal(null, null));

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

    const announceWorkingCopySaved = (res) => {
      const action = res.file && res.file.action;
      if (action === 'reused') {
        toast('نسخة العمل الحالية مطابقة وموجودة بالفعل — لم يُنشأ ملف مكرر');
      } else if (action === 'updated') {
        toast('تم تحديث نسخة العمل الحالية في مسارها المحلي الثابت');
      } else {
        toast('تم إنشاء نسخة العمل المحلية للمراجعة (دون تجميد المسوّدة)');
      }
    };

    const askToPreserveExternalWorkingCopy = () => openModal({
      title: 'تم اكتشاف تعديل خارجي',
      icon: 'alert',
      bodyHtml: `
        <div class="stack">
          <p>اكتشف مَتْن أن ملف نسخة العمل عُدّل خارج البرنامج، غالبًا في Microsoft Word.</p>
          <p>لن يستبدل البرنامج هذا التعديل تلقائيًا.</p>
          <p>عند المتابعة، سيحفظ مَتْن نسخة مستقلة من الملف المعدّل بجانب نسخة العمل، ثم يحدّث نسخة العمل من بيانات المسوّدة الحالية.</p>
        </div>
      `,
      footHtml: `
        <button class="btn outline" type="button" data-close-dlg>إلغاء</button>
        <button class="btn primary" type="button" data-preserve-external>الاحتفاظ بنسخة خارجية والتحديث</button>
      `,
      onMount(content, { setError, close }) {
        const confirmButton = content.querySelector('[data-preserve-external]');
        confirmButton.onclick = async () => {
          confirmButton.disabled = true;
          try {
            const res = await CE.call('save_working_copy', {
              depot_id: state.depotId,
              template_key: 'acte',
              backup_external: true,
            });
            close();
            announceWorkingCopySaved(res);
            if (res.file && res.file.backup_path) {
              toast(`تم الاحتفاظ بالتعديل الخارجي في: ${res.file.backup_path}`);
            }
            await M.views.editor(root);
          } catch (err) {
            confirmButton.disabled = false;
            setError(err.message);
          }
        };
      },
    });

    const downloadWorkingCopyHandler = async () => {
      try {
        if (state.dirtyMd) {
          await CE.call('save_draft', { depot_id: state.depotId, markdown: state.draftMd, reason: 'حفظ قبل تحديث نسخة العمل' });
          state.dirtyMd = false;
        }
        const res = await CE.call('save_working_copy', {
          depot_id: state.depotId,
          template_key: 'acte',
          backup_external: false,
        });
        announceWorkingCopySaved(res);
        await M.views.editor(root);
      } catch (err) {
        if (String(err && err.message || err).includes('الاحتفاظ بنسخة خارجية والتحديث')) {
          askToPreserveExternalWorkingCopy();
          return;
        }
        toast(err.message, 'error');
      }
    };
    bindClick('#btnDownloadWorkingCopy', downloadWorkingCopyHandler);
    bindClick('#railWorkingCopyBtn', downloadWorkingCopyHandler);
    bindClick('#lcWorkingCopyBtn', downloadWorkingCopyHandler);
    bindClick('#lcOpenWorkingCopyBtn', async () => {
      try {
        await CE.call('open_working_copy', { depot_id: state.depotId, template_key: 'acte' });
      } catch (err) {
        toast(err.message, 'error');
      }
    });
    bindClick('#lcRevealWorkingCopyBtn', async () => {
      try {
        await CE.call('reveal_working_copy', { depot_id: state.depotId, template_key: 'acte' });
      } catch (err) {
        toast(err.message, 'error');
      }
    });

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
    bindClick('#btnIndexNow', indexHandler);
    bindClick('#lcIndexBtn', indexHandler);
    bindClick('#goLifecycleFromPaper', () => { state.editorMode = 'lifecycle'; M.views.editor(root); });
    bindClick('#lcGoLicenseSettings', () => M.navigate('settings'));

    const approveHandler = () => M.modals.openApproveModal(detail);
    bindClick('#btnApprove', approveHandler);

    const newRevHandler = () => M.modals.openReasonModal('فتح مراجعة جديدة (-R)', 'سبب فتح الإصدار الجديد (مطلوب للتدقيق)', async (reason) => {
      await CE.call('open_new_revision', { depot_id: state.depotId, reason });
      toast('تم فتح إصدار جديد للمسوّدة');
      await M.views.editor(root);
    });
    bindClick('#btnNewRev', newRevHandler);
    bindClick('#bannerNewRev', newRevHandler);
    bindClick('#btnExportDocx', () => M.modals.openExportModal(detail));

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
      btn.onclick = async () => {
        try {
          const picked = await CE.pickOpenFile({
            caption: 'اختر ملف الوثيقة المرفقة',
            accept: '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png',
            filter: 'وثائق (PDF/JPG/PNG) (*.pdf *.jpg *.jpeg *.png)',
          });
          if (!picked) return;
          await CE.call('attach_document', {
            depot_id: state.depotId,
            label: btn.dataset.attachLabel,
            filename: picked.filename,
            source_path: picked.source_path,
          });
          toast(`تم إرفاق «${picked.filename}» ببصمة SHA-256`);
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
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
          const saved = await CE.saveGeneratedFile(res.file.id);
          if (!saved.cancelled) toast(`تم حفظ الملف: ${saved.filename || ''}`);
          await M.views.editor(root);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    }

    root.querySelectorAll('[data-download-file]').forEach((btn) => {
      btn.onclick = async () => {
        try {
          const saved = await CE.saveGeneratedFile(Number(btn.dataset.downloadFile));
          if (!saved.cancelled) toast(`تم حفظ الملف: ${saved.filename || ''}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      };
    });

    bindClick('#lcRegBtn', () => M.modals.openIntegrationModal('registration'));
    bindClick('#lcPubBtn', () => M.modals.openIntegrationModal('publication'));
    bindClick('#lcDelivBtn', () => M.modals.openDeliveryModal());
    bindClick('#lcArchBtn', async () => {
      try {
        await CE.call('archive_package', { depot_id: state.depotId });
        toast('تم إنشاء حزمة الأرشيف وتوثيق بصمتها');
        await M.views.editor(root);
      } catch (err) {
        toast(err.message, 'error');
      }
    });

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
        if (res.file_id) await CE.saveGeneratedFile(res.file_id);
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
  };
})();
