import { useEffect, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeEncryptionStatus } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { ScalesIcon } from '../../components/Icons';

interface SecuritySectionProps {
  encryption: CeEncryptionStatus;
  autoManaged: boolean;
  idleLockMinutes: number;
  onNotify: (kind: 'ok' | 'error', message: string) => void;
  onOpenUnlock: () => void;
  onOpenRotate: () => void;
}

export function SecuritySection({
  encryption,
  autoManaged,
  idleLockMinutes,
  onNotify,
  onOpenUnlock,
  onOpenRotate,
}: SecuritySectionProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const [minutesInput, setMinutesInput] = useState(String(idleLockMinutes));

  useEffect(() => {
    setMinutesInput(String(idleLockMinutes));
  }, [idleLockMinutes]);

  const idleMutation = useMutation({
    mutationFn: (minutes: number) => api.setIdleLock(minutes),
    onSuccess: async (_res, minutes) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.securityStatus() }),
      ]);
      onNotify(
        'ok',
        minutes ? `تم ضبط القفل التلقائي على ${minutes} دقيقة` : 'تم تعطيل القفل التلقائي',
      );
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر حفظ مهلة القفل التلقائي'));
    },
  });

  const lockMutation = useMutation({
    mutationFn: () => api.lockEncryption(),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.securityStatus() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
      ]);
      onNotify('ok', 'تم قفل الخزنة');
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر قفل الخزنة'));
    },
  });

  function handleIdleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsed = Number(minutesInput || 0);
    if (!Number.isFinite(parsed)) return;
    idleMutation.mutate(parsed);
  }

  const tagClass = !encryption.configured
    ? 'ce-tag warn'
    : !encryption.unlocked
      ? 'ce-tag warn'
      : 'ce-tag ok';

  const tagLabel = !encryption.configured
    ? 'غير مشفّر'
    : !encryption.unlocked
      ? 'مقفول'
      : autoManaged
        ? 'مفتوح بمفتاح النظام'
        : 'مفتوح بعبارة مرور';

  const busy = idleMutation.isPending || lockMutation.isPending;

  return (
    <section className="ce-card" id="settingsSecuritySection">
      <div className="ce-card-head">
        <h2>
          <ScalesIcon size={18} />
          <span>قفل الخمول والوصول المشفّر</span>
        </h2>
        <span className={tagClass}>{tagLabel}</span>
      </div>

      <p className="muted matn-security-caption">
        برنامج مخصّص لمستخدم واحد على حاسوب واحد — تُقفل الجلسة تلقائيًا عند انتهاء مهلة عدم النشاط
        (الافتراضي: 15 دقيقة).
      </p>

      <form className="inline matn-idle-form" onSubmit={handleIdleSubmit}>
        <label className="formlabel matn-idle-input" htmlFor="idleLockMinutesInput">
          القفل التلقائي عند عدم الاستخدام (دقائق، 0 = معطّل)
          <input
            id="idleLockMinutesInput"
            type="number"
            min={0}
            max={240}
            name="minutes"
            value={minutesInput}
            onChange={(event) => setMinutesInput(event.target.value)}
            disabled={busy}
          />
        </label>
        <button className="btn outline small matn-idle-save" type="submit" disabled={busy}>
          حفظ
        </button>
      </form>

      {encryption.configured && !autoManaged ? (
        <>
          <div className="inline" style={{ gap: 8, flexWrap: 'wrap' }}>
            {!encryption.unlocked ? (
              <button
                className="btn primary small"
                type="button"
                disabled={busy}
                onClick={onOpenUnlock}
              >
                فتح الخزنة بعبارة المرور
              </button>
            ) : (
              <>
                <button
                  className="btn outline small"
                  type="button"
                  disabled={busy}
                  onClick={() => lockMutation.mutate()}
                >
                  قفل الآن
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  disabled={busy}
                  onClick={onOpenRotate}
                >
                  تغيير عبارة المرور
                </button>
              </>
            )}
          </div>
          <div className="notice matn-settings-notice-top">
            هذه البيانات محمية بعبارة مرور محلية؛ احتفظ بها لفتحها واستعادة نسخها الاحتياطية.
          </div>
        </>
      ) : encryption.configured ? (
        <div className="notice matn-settings-notice-top">
          الخزنة محمية بمفتاح النظام التلقائي وتُقفل الجلسة تلقائيًا بعد انتهاء مهلة الخمول.
        </div>
      ) : (
        <div className="notice warm matn-settings-notice-top">
          التشفير غير مهيّأ على قاعدة البيانات الحالية (وضع تطوير/نص واضح).
        </div>
      )}
    </section>
  );
}
