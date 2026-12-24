import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { CloseIcon, ScalesIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface UnlockVaultDialogProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (message: string) => void;
}

export function UnlockVaultDialog({ open, onClose, onSuccess }: UnlockVaultDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [passphrase, setPassphrase] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setPassphrase('');
      setFormError(null);
    }
  }, [open]);

  const mutation = useMutation({
    mutationFn: async (secret: string) => {
      const res = await api.unlockEncryption(secret);
      if (!res.unlocked) {
        throw new Error('عبارة المرور غير صحيحة');
      }
      return res;
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.securityStatus() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
      ]);
      onSuccess('تم فتح الخزنة');
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'عبارة المرور غير صحيحة'));
    },
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: mutation.isPending,
    onClose,
    initialFocusRef: inputRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!passphrase) return;
    setFormError(null);
    mutation.mutate(passphrase);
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
        aria-labelledby="matn-unlock-vault-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-unlock-vault-title">
            <ScalesIcon size={19} />
            <span>فتح الخزنة بعبارة المرور</span>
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

            <label className="formlabel" htmlFor="matn-unlock-pass-input">
              عبارة المرور *
              <input
                ref={inputRef}
                id="matn-unlock-pass-input"
                name="passphrase"
                type="password"
                required
                autoComplete="current-password"
                value={passphrase}
                onChange={(event) => setPassphrase(event.target.value)}
                disabled={mutation.isPending}
              />
            </label>
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? 'جارٍ الفتح...' : 'فتح'}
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
