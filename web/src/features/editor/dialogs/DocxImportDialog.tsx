import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { CeDepotDetailResponse, CeDocxImportPreview } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, UploadIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface DocxImportDialogProps {
  open: boolean;
  depotId: number;
  preview: CeDocxImportPreview | null;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

export function DocxImportDialog({
  open,
  depotId,
  preview,
  onClose,
  onApplied,
}: DocxImportDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const [markdown, setMarkdown] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !preview) return;
    setMarkdown(preview.markdown || '');
    setFormError(null);
  }, [open, preview]);

  const applyMutation = useMutation({
    mutationFn: () =>
      api.docxImportApply({
        depot_id: depotId,
        markdown,
        filename: preview?.filename || 'import.docx',
      }),
    onSuccess: (view) => {
      onApplied(view, 'تم استيراد ملف Word وحفظ لقطة إصدار جديدة');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر اعتماد استيراد ملف Word')),
  });

  useDialogFocusTrap({
    open: open && preview != null,
    dialogRef,
    busy: applyMutation.isPending,
    onClose,
    initialFocusRef: textareaRef,
  });

  if (!open || !preview) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (applyMutation.isPending) return;
    setFormError(null);
    applyMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !applyMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-docx-import-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-docx-import-title">
            <UploadIcon size={18} />
            <span>استيراد Word: {preview.filename}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={applyMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <div className="ce-kpis">
              <div className="ce-kpi">
                <span>البنود المكتشفة</span>
                <strong>{preview.clause_count}</strong>
              </div>
              <div className="ce-kpi ok">
                <span>مضاف</span>
                <strong>{preview.diff?.summary?.added ?? 0}</strong>
              </div>
              <div className="ce-kpi warn">
                <span>معدّل</span>
                <strong>{preview.diff?.summary?.modified ?? 0}</strong>
              </div>
              <div className="ce-kpi">
                <span>محذوف</span>
                <strong>{preview.diff?.summary?.removed ?? 0}</strong>
              </div>
            </div>

            {preview.warnings && preview.warnings.length > 0 ? (
              <div className="notice warm matn-followup-notice">
                {preview.warnings.map((w, idx) => (
                  <div key={idx}>• {w}</div>
                ))}
              </div>
            ) : null}

            <label className="formlabel" htmlFor="docxImportMd">
              النص المحوّل (قابل للمراجعة قبل الاستيراد)
              <textarea
                ref={textareaRef}
                id="docxImportMd"
                rows={10}
                className="source"
                value={markdown}
                onChange={(e) => setMarkdown(e.target.value)}
                disabled={applyMutation.isPending}
              />
            </label>

            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button
              className="btn primary"
              type="submit"
              id="docxApplyBtn"
              disabled={applyMutation.isPending}
            >
              {applyMutation.isPending ? 'جارٍ الاعتماد...' : 'اعتماد الاستيراد وحفظ لقطة'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={applyMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
