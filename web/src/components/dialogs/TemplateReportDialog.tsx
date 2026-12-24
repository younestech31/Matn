import { useRef } from 'react';
import { CloseIcon, DocIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface TemplateReportDialogProps {
  open: boolean;
  templateKey: string;
  report: Record<string, unknown> | null;
  onClose: () => void;
}

export function TemplateReportDialog({
  open,
  templateKey,
  report,
  onClose,
}: TemplateReportDialogProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useDialogFocusTrap({
    open,
    dialogRef,
    onClose,
    initialFocusRef: closeBtnRef,
  });

  if (!open || !report) return null;

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-template-report-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-template-report-title">
            <DocIcon size={19} />
            <span>تقرير القالب: {templateKey}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <pre className="matn-report-pre" dir="ltr">
            {JSON.stringify(report, null, 2)}
          </pre>
        </div>

        <div className="matn-modal-foot">
          <button ref={closeBtnRef} className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
