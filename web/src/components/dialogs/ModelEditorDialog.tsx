import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeModeleDetail } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { CloseIcon, ListCheckIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

const DEFAULT_NEW_MARKDOWN =
  '# تمهيد\nحُرر هذا العقد بين [الطرف الأول] و[الطرف الثاني].\n\n# محل العقد\nاتفق الطرفان على [موضوع العقد].\n';

interface ModelEditorDialogProps {
  open: boolean;
  modele: CeModeleDetail | null;
  actTypes: string[];
  onClose: () => void;
  onSaved: (modele: CeModeleDetail, isEdit: boolean) => void;
}

/**
 * Accessible contract model Create/Edit dialog matching openModelEditorModal in
 * web/js/features/models_backup.js. Clause & variable counting delegates strictly to
 * Python markdown_stats (no TypeScript regex parsing).
 */
export function ModelEditorDialog({
  open,
  modele,
  actTypes,
  onClose,
  onSaved,
}: ModelEditorDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const labelInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const statsSeqRef = useRef(0);
  const statsTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastSelectionRef = useRef<{ start: number; end: number } | null>(null);
  const pendingSelectionRef = useRef<{ start: number; end: number } | null>(null);

  const isEdit = Boolean(modele && modele.id);
  const baseActTypes = actTypes.length > 0 ? actTypes : ['عام'];
  const defaultType = isEdit && modele ? modele.type_label : baseActTypes[0] || 'عام';
  const typeOptions =
    defaultType && !baseActTypes.includes(defaultType)
      ? [...baseActTypes, defaultType]
      : baseActTypes;

  const [label, setLabel] = useState('');
  const [typeLabel, setTypeLabel] = useState(defaultType);
  const [markdown, setMarkdown] = useState(DEFAULT_NEW_MARKDOWN);
  const [statsText, setStatsText] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        label: label.trim(),
        type_label: typeLabel.trim(),
        markdown,
      };
      if (isEdit && modele) {
        return api.modeleUpdate({
          modele_id: modele.id,
          ...payload,
        });
      }
      return api.modeleCreate(payload);
    },
    onSuccess: async (res) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.modelsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      onSaved(res.modele, isEdit);
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'تعذّر حفظ نموذج العقد'));
    },
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: labelInputRef,
  });

  function clearStatsTimer() {
    if (statsTimerRef.current !== null) {
      clearTimeout(statsTimerRef.current);
      statsTimerRef.current = null;
    }
  }

  function scheduleStats(text: string, immediate = false) {
    const sequence = ++statsSeqRef.current;
    clearStatsTimer();

    const run = async () => {
      try {
        const res = await api.markdownStats(text);
        if (sequence !== statsSeqRef.current) return;
        setStatsText(`${res.clause_count} بند · ${res.variable_count} متغير فريد`);
      } catch {
        if (sequence === statsSeqRef.current) {
          setStatsText('');
        }
      }
    };

    if (immediate) {
      void run();
      return;
    }

    statsTimerRef.current = setTimeout(() => {
      void run();
    }, 250);
  }

  useEffect(() => {
    if (!open) {
      clearStatsTimer();
      statsSeqRef.current += 1;
      lastSelectionRef.current = null;
      pendingSelectionRef.current = null;
      return;
    }
    const nextLabel = isEdit && modele ? modele.label : '';
    const nextType = isEdit && modele ? modele.type_label : baseActTypes[0] || 'عام';
    const nextMd = isEdit && modele ? modele.markdown || '' : DEFAULT_NEW_MARKDOWN;

    lastSelectionRef.current = { start: nextMd.length, end: nextMd.length };
    pendingSelectionRef.current = null;
    setLabel(nextLabel);
    setTypeLabel(nextType);
    setMarkdown(nextMd);
    setStatsText('');
    setFormError(null);
    scheduleStats(nextMd, true);

    return () => {
      clearStatsTimer();
      statsSeqRef.current += 1;
    };
  }, [open, isEdit, modele?.id, modele?.label, modele?.type_label, modele?.markdown]);

  useEffect(() => {
    const pending = pendingSelectionRef.current;
    if (!pending) return;
    pendingSelectionRef.current = null;
    const area = textareaRef.current;
    if (!area) return;
    area.focus();
    area.setSelectionRange(pending.start, pending.end);
    lastSelectionRef.current = { start: pending.start, end: pending.end };
  }, [markdown]);

  if (!open) return null;

  function syncTextareaSelection(area: HTMLTextAreaElement) {
    lastSelectionRef.current = {
      start: area.selectionStart ?? area.value.length,
      end: area.selectionEnd ?? area.value.length,
    };
  }

  function handleMarkdownChange(nextText: string, area?: HTMLTextAreaElement) {
    if (area) {
      syncTextareaSelection(area);
    } else {
      lastSelectionRef.current = { start: nextText.length, end: nextText.length };
    }
    setMarkdown(nextText);
    scheduleStats(nextText);
  }

  function handleInsertClause() {
    const suffix = markdown.endsWith('\n') ? '\n' : '\n\n';
    const nextText = `${markdown}${suffix}# عنوان البند الجديد\nنص البند مع [اسم المتغير].\n`;
    const endSelection = { start: nextText.length, end: nextText.length };
    lastSelectionRef.current = endSelection;
    pendingSelectionRef.current = endSelection;
    setMarkdown(nextText);
    scheduleStats(nextText);
  }

  function handleInsertVariable() {
    const fallback = markdown.length;
    const saved = lastSelectionRef.current;
    const start = saved ? Math.max(0, Math.min(saved.start, saved.end, fallback)) : fallback;
    const end = saved ? Math.max(start, Math.min(Math.max(saved.start, saved.end), fallback)) : start;
    const token = '[اسم المتغير]';
    const nextText = markdown.slice(0, start) + token + markdown.slice(end);
    const innerSelection = { start: start + 1, end: start + token.length - 1 };
    lastSelectionRef.current = innerSelection;
    pendingSelectionRef.current = innerSelection;
    setMarkdown(nextText);
    scheduleStats(nextText);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveMutation.isPending) return;
    setFormError(null);
    saveMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !saveMutation.isPending) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-model-editor-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-model-editor-title">
            <ListCheckIcon size={18} />
            <span>{isEdit && modele ? `تحرير نموذج العقد: ${modele.label}` : 'إنشاء نموذج عقد جديد'}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={saveMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <p className="explain" style={{ marginBottom: 12 }}>
            هذا <strong>نموذج عقد</strong> يحدّد البنود والصياغة والمتغيرات بصيغة{' '}
            <code># عنوان البند</code> و<code>[اسم المتغير]</code>. تعديله لا يغيّر المسوّدات السابقة ولا يمسّ قالب Word المرجعي الموحّد.
          </p>

          <form id="matnModelEditorForm" className="matn-model-form" onSubmit={handleSubmit}>
            <div className="ce-form-grid">
              <label className="formlabel">
                اسم النموذج *
                <input
                  ref={labelInputRef}
                  name="label"
                  required
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="مثال: عقد إيجار تجاري — بنود المكتب"
                  disabled={saveMutation.isPending}
                />
              </label>
              <label className="formlabel">
                نوع العقد
                <select
                  name="type_label"
                  value={typeLabel}
                  onChange={(e) => setTypeLabel(e.target.value)}
                  disabled={saveMutation.isPending}
                >
                  {typeOptions.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="matn-model-toolbar">
              <div className="inline">
                <button
                  className="btn outline small"
                  type="button"
                  onClick={handleInsertClause}
                  disabled={saveMutation.isPending}
                >
                  + بند
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  onClick={handleInsertVariable}
                  disabled={saveMutation.isPending}
                >
                  + [متغير]
                </button>
              </div>
              <span className="muted matn-model-stats" aria-live="polite">
                {statsText}
              </span>
            </div>

            <textarea
              ref={textareaRef}
              name="markdown"
              aria-label="نص النموذج وبنوده"
              className="ce-md-area matn-model-md-area"
              required
              value={markdown}
              onChange={(e) => handleMarkdownChange(e.target.value, e.currentTarget)}
              onSelect={(e) => syncTextareaSelection(e.currentTarget)}
              onBlur={(e) => syncTextareaSelection(e.currentTarget)}
              disabled={saveMutation.isPending}
            />

            {formError ? (
              <div className="notice warm" role="alert">
                {formError}
              </div>
            ) : null}
          </form>
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn primary"
            type="submit"
            form="matnModelEditorForm"
            disabled={saveMutation.isPending}
          >
            {saveMutation.isPending
              ? 'جارٍ الحفظ...'
              : isEdit
                ? 'حفظ التعديلات على النموذج'
                : 'حفظ النموذج الجديد'}
          </button>
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={saveMutation.isPending}
          >
            إلغاء
          </button>
        </div>
      </div>
    </div>
  );
}
