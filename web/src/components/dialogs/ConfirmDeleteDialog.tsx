import { useRef } from 'react';
import { CloseIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface ConfirmDeleteDialogProps {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  busyLabel?: string;
  tone?: 'danger' | 'primary';
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

/**
 * Accessible in-app confirmation modal replacing window.confirm() across QWebEngine/iframe views.
 */
export function ConfirmDeleteDialog({
  open,
  title,
  message,
  confirmLabel = 'حذف',
  busyLabel = 'جارٍ الحذف...',
  tone = 'danger',
  busy = false,
  onCancel,
  onConfirm,
}: ConfirmDeleteDialogProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);

  useDialogFocusTrap({
    open,
    dialogRef,
    busy,
    onClose: onCancel,
    initialFocusRef: cancelBtnRef,
  });

  if (!open) return null;

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) {
          onCancel();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-confirm"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="matn-confirm-title"
        aria-describedby="matn-confirm-message"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-confirm-title">{title}</h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onCancel}
            disabled={busy}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <p id="matn-confirm-message" className="explain">
            {message}
          </p>
        </div>

        <div className="matn-modal-foot">
          <button
            className={tone === 'danger' ? 'btn outline redText' : 'btn primary'}
            type="button"
            onClick={onConfirm}
            disabled={busy}
          >
            {busy ? busyLabel : confirmLabel}
          </button>
          <button
            ref={cancelBtnRef}
            className="btn outline"
            type="button"
            onClick={onCancel}
            disabled={busy}
          >
            إلغاء
          </button>
        </div>
      </div>
    </div>
  );
}
