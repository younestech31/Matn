import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { CloseIcon, ScalesIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface RotatePassphraseDialogProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (message: string) => void;
}

export function RotatePassphraseDialog({
  open,
  onClose,
  onSuccess,
}: RotatePassphraseDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const currentRef = useRef<HTMLInputElement | null>(null);

  const [currentPass, setCurrentPass] = useState('');
  const [nextPass, setNextPass] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setCurrentPass('');
      setNextPass('');
      setFormError(null);
    }
  }, [open]);

  const mutation = useMutation({
    mutationFn: ({ current, nextPassphrase }: { current: string; nextPassphrase: string }) =>
      api.rotatePassphrase(current, nextPassphrase),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.securityStatus() }),
      ]);
      onSuccess('تم تغيير عبارة المرور بنجاح');
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'تعذّر تغيير عبارة المرور'));
    },
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: mutation.isPending,
    onClose,
    initialFocusRef: currentRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!currentPass || nextPass.length < 8) return;
    setFormError(null);
    mutation.mutate({ current: currentPass, nextPassphrase: nextPass });
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !mutation.isPending) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-confirm"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-rotate-pass-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-rotate-pass-title">
            <ScalesIcon size={19} />
            <span>تغيير عبارة المرور المحلية</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={mutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="matn-modal-form-wrap">
          <div className="matn-modal-body matn-model-form">
            {formError ? (
              <div className="notice warm" role="alert">
                {formError}
              </div>
            ) : null}

            <label className="formlabel" htmlFor="matn-rotate-current-input">
              العبارة الحالية *
              <input
                ref={currentRef}
                id="matn-rotate-current-input"
                name="current"
                type="password"
                required
                autoComplete="current-password"
                value={currentPass}
                onChange={(event) => setCurrentPass(event.target.value)}
                disabled={mutation.isPending}
              />
            </label>

            <label className="formlabel" htmlFor="matn-rotate-new-input">
              العبارة الجديدة (8 محارف+) *
              <input
                id="matn-rotate-new-input"
                name="new"
                type="password"
                minLength={8}
                required
                autoComplete="new-password"
                value={nextPass}
                onChange={(event) => setNextPass(event.target.value)}
                disabled={mutation.isPending}
              />
            </label>
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? 'جارٍ التحديث...' : 'تحديث عبارة المرور'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={mutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
