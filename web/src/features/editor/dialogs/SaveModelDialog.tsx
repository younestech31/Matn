import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../../api/ceApi';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, ListIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface SaveModelDialogProps {
  open: boolean;
  depotId: number;
  defaultTypeLabel: string;
  actTypes: string[];
  onClose: () => void;
  onSaved: (message: string) => void;
}

export function SaveModelDialog({
  open,
  depotId,
  defaultTypeLabel,
  actTypes,
  onClose,
  onSaved,
}: SaveModelDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const labelInputRef = useRef<HTMLInputElement | null>(null);

  const typeOptions = actTypes.length > 0 ? actTypes : ['عام'];
  const effectiveDefaultType = defaultTypeLabel || typeOptions[0] || 'عام';
  const mergedOptions = typeOptions.includes(effectiveDefaultType)
    ? typeOptions
    : [...typeOptions, effectiveDefaultType];

  const [label, setLabel] = useState('');
  const [typeLabel, setTypeLabel] = useState(effectiveDefaultType);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setLabel('');
    setTypeLabel(effectiveDefaultType);
    setFormError(null);
  }, [open, effectiveDefaultType]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.modeleSave({
        depot_id: depotId,
        label: label.trim(),
        type_label: typeLabel.trim(),
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.modelsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      onSaved('تم حفظ النموذج في «نماذج العقود»');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر حفظ النموذج')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: labelInputRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveMutation.isPending || !label.trim()) return;
    setFormError(null);
    saveMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saveMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-save-model-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-save-model-title">
            <ListIcon size={18} />
            <span>حفظ صياغة العقد الحالي كنموذج عقد</span>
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

        <form id="modelSaveForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <p className="explain">
              تُحفظ بنية البنود وصياغتها والمتغيرات فقط في قسم <strong>نماذج العقود</strong> (دون
              قيم الأطراف أو المبالغ الخاصة بهذا الملف، ودون أي مساس بقالب Word الرسمي الثابت).
            </p>
            <div className="stack" style={{ gap: 10 }}>
              <label className="formlabel">
                اسم نموذج العقد *
                <input
                  ref={labelInputRef}
                  name="label"
                  required
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="مثال: بيع عقار سكني — صياغة المكتب المعتادة"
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
                  {mergedOptions.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ النموذج'}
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
        </form>
      </div>
    </div>
  );
}
