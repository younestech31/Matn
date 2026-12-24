import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeCreateDepotResult } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { CloseIcon, PlusIcon, ScalesIcon } from '../Icons';

interface NewDepotDialogProps {
  open: boolean;
  actTypes: string[];
  onClose: () => void;
  onGoToSettings: () => void;
  onCreated: (result: CeCreateDepotResult) => void;
}

export function NewDepotDialog({
  open,
  actTypes,
  onClose,
  onGoToSettings,
  onCreated,
}: NewDepotDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const firstInputRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const typeOptions = actTypes.length > 0 ? actTypes : ['بيع عقار'];

  const [party1, setParty1] = useState('');
  const [party2, setParty2] = useState('');
  const [typeLabel, setTypeLabel] = useState(typeOptions[0]);
  const [declaredValue, setDeclaredValue] = useState('0');
  const [phone1, setPhone1] = useState('');
  const [phone2, setPhone2] = useState('');
  const [note, setNote] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const securityQuery = useQuery({
    queryKey: ceQueryKeys.securityStatus(),
    queryFn: () => api.securityStatus(),
    enabled: open,
    staleTime: 0,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.createDepot({
        party1,
        party2,
        type_label: typeLabel,
        declared_value: Number(declaredValue || 0),
        phone1,
        phone2,
        note,
      }),
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() });
      onCreated(result);
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'تعذّر إنشاء الملف'));
    },
  });

  useEffect(() => {
    if (!open) {
      if (previousFocusRef.current) {
        previousFocusRef.current.focus();
        previousFocusRef.current = null;
      }
      return;
    }
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setParty1('');
    setParty2('');
    setTypeLabel(typeOptions[0]);
    setDeclaredValue('0');
    setPhone1('');
    setPhone2('');
    setNote('');
    setFormError(null);
  }, [open, typeOptions[0]]);

  useEffect(() => {
    if (open && securityQuery.isSuccess && !securityQuery.data.locked) {
      firstInputRef.current?.focus();
    }
  }, [open, securityQuery.isSuccess, securityQuery.data?.locked]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape' && !createMutation.isPending) {
        onClose();
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, createMutation.isPending, onClose]);

  if (!open) return null;

  const isLocked = Boolean(securityQuery.isSuccess && securityQuery.data.locked);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (createMutation.isPending) return;
    setFormError(null);
    createMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !createMutation.isPending) {
          onClose();
        }
      }}
    >
      <div
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-new-depot-title"
      >
        <div className="matn-modal-head">
          <h2 id="matn-new-depot-title">
            {isLocked ? <ScalesIcon size={18} /> : <PlusIcon size={18} />}
            <span>{isLocked ? 'فتح البيانات المشفّرة سابقًا' : 'تسجيل ملف إيداع جديد'}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={createMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          {securityQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ التحقق من حالة الخزنة...
            </p>
          ) : null}

          {securityQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(securityQuery.error, 'تعذّر التحقق من حالة الأمان')}
            </div>
          ) : null}

          {isLocked ? (
            <div>
              <p className="explain">
                البيانات مشفّرة من إعداد سابق والخزنة مقفلة؛ افتحها بعبارة المرور للمتابعة.
              </p>
              <p className="muted" style={{ marginTop: 8 }}>
                التشفير يحمي الخزنة والأعمدة المصنّفة، لكنه لا يشفّر ملف SQLite كاملًا؛ فعّل تشفير القرص أيضًا.
              </p>
            </div>
          ) : null}

          {securityQuery.isSuccess && !isLocked ? (
            <form id="matnNewDepotForm" onSubmit={handleSubmit}>
              <div className="ce-form-grid">
                <label className="formlabel">
                  الطرف الأول *
                  <input
                    ref={firstInputRef}
                    name="party1"
                    value={party1}
                    onChange={(e) => setParty1(e.target.value)}
                    placeholder="الاسم الكامل"
                    disabled={createMutation.isPending}
                  />
                </label>
                <label className="formlabel">
                  الطرف الثاني
                  <input
                    name="party2"
                    value={party2}
                    onChange={(e) => setParty2(e.target.value)}
                    placeholder="الاسم الكامل"
                    disabled={createMutation.isPending}
                  />
                </label>
                <label className="formlabel">
                  نوع العقد
                  <select
                    name="type_label"
                    value={typeLabel}
                    onChange={(e) => setTypeLabel(e.target.value)}
                    disabled={createMutation.isPending}
                  >
                    {typeOptions.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="formlabel">
                  القيمة المصرحة (دج)
                  <input
                    type="number"
                    step="0.01"
                    name="declared_value"
                    value={declaredValue}
                    onChange={(e) => setDeclaredValue(e.target.value)}
                    disabled={createMutation.isPending}
                  />
                </label>
                <label className="formlabel">
                  هاتف الطرف الأول
                  <input
                    name="phone1"
                    dir="ltr"
                    value={phone1}
                    onChange={(e) => setPhone1(e.target.value)}
                    disabled={createMutation.isPending}
                  />
                </label>
                <label className="formlabel">
                  هاتف الطرف الثاني
                  <input
                    name="phone2"
                    dir="ltr"
                    value={phone2}
                    onChange={(e) => setPhone2(e.target.value)}
                    disabled={createMutation.isPending}
                  />
                </label>
              </div>
              <label className="formlabel" style={{ marginTop: 10 }}>
                ملاحظات الاستقبال
                <textarea
                  name="note"
                  rows={2}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  disabled={createMutation.isPending}
                />
              </label>
              {formError ? (
                <div className="notice warm" role="alert" style={{ marginTop: 10 }}>
                  {formError}
                </div>
              ) : null}
            </form>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          {isLocked ? (
            <button
              className="btn primary"
              type="button"
              onClick={() => {
                onClose();
                onGoToSettings();
              }}
            >
              إعدادات الأمان
            </button>
          ) : securityQuery.isError ? (
            <button
              className="btn outline"
              type="button"
              onClick={() => void securityQuery.refetch()}
            >
              إعادة المحاولة
            </button>
          ) : securityQuery.isSuccess ? (
            <button
              className="btn primary"
              type="submit"
              form="matnNewDepotForm"
              disabled={createMutation.isPending}
            >
              {createMutation.isPending ? 'جارٍ الإنشاء...' : 'إنشاء الملف'}
            </button>
          ) : null}
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={createMutation.isPending}
          >
            إلغاء
          </button>
        </div>
      </div>
    </div>
  );
}
