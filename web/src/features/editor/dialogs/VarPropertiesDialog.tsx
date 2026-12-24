import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { normalizeDepotDetail } from '../../../api/ceApi';
import type { CeDepotDetailResponse, CeKeyLabelItem, CeVariable } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, NextArrowIcon, SettingsIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface VarPropertiesDialogProps {
  open: boolean;
  depotId: number;
  variable: CeVariable | null;
  variableTypes: CeKeyLabelItem[];
  isFrozen: boolean;
  onClose: () => void;
  onJumpToClause: (pos: number) => void;
  onApplied: (view?: CeDepotDetailResponse, message?: string) => void;
}

export function VarPropertiesDialog({
  open,
  depotId,
  variable,
  variableTypes,
  isFrozen,
  onClose,
  onJumpToClause,
  onApplied,
}: VarPropertiesDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const nameInputRef = useRef<HTMLInputElement | null>(null);

  const [newName, setNewName] = useState('');
  const [vtype, setVtype] = useState('text');
  const [value, setValue] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !variable) return;
    setNewName(variable.name);
    setVtype(variable.vtype || 'text');
    setValue(variable.value || '');
    setFormError(null);
  }, [open, variable]);

  const occQuery = useQuery({
    queryKey: ['ce', 'var_occurrences', depotId, variable?.name ?? ''],
    queryFn: () => api.varOccurrences(depotId, variable!.name),
    enabled: open && Boolean(variable?.name),
    staleTime: 0,
  });

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!variable) throw new Error('المتغير غير محدد');
      const trimmed = newName.trim();
      if (trimmed !== variable.name) {
        await api.varRename(depotId, variable.name, trimmed);
      }
      return api.setVariable({
        depot_id: depotId,
        name: trimmed,
        value,
        vtype,
      });
    },
    onSuccess: (view) => {
      onApplied(normalizeDepotDetail(view), 'تم تحديث المتغير بنجاح');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر تحديث المتغير')),
  });

  const removeMutation = useMutation({
    mutationFn: async () => {
      if (!variable) throw new Error('المتغير غير محدد');
      return api.varRemove(depotId, variable.name, '');
    },
    onSuccess: (res) => {
      onApplied(
        res.view ? normalizeDepotDetail(res.view) : undefined,
        'تمت إزالة المتغير من النص',
      );
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر حذف المتغير')),
  });

  const busy = saveMutation.isPending || removeMutation.isPending;

  useDialogFocusTrap({
    open: open && variable != null,
    dialogRef,
    busy,
    onClose,
    initialFocusRef: !isFrozen ? nameInputRef : undefined,
  });

  if (!open || !variable) return null;

  const occItems = occQuery.data?.items ?? [];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || isFrozen) return;
    setFormError(null);
    saveMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-var-props-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-var-props-title">
            <SettingsIcon size={18} />
            <span>خصائص المتغير: {variable.name}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form id="matnVarPropForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <div className="ce-form-grid">
              <label className="formlabel">
                اسم المتغير (يُعاد تسميته في كامل العقد)
                <input
                  ref={nameInputRef}
                  name="new_name"
                  required
                  value={newName}
                  disabled={isFrozen || busy}
                  onChange={(e) => setNewName(e.target.value)}
                />
              </label>
              <label className="formlabel">
                النوع الدلالي
                <select
                  name="vtype"
                  value={vtype}
                  disabled={isFrozen || busy}
                  onChange={(e) => setVtype(e.target.value)}
                >
                  {variableTypes.map((t) => (
                    <option key={t.key} value={t.key}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <label className="formlabel">
              القيمة الحالية
              <input
                name="value"
                value={value}
                disabled={isFrozen || busy}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>

            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}

            <hr className="matn-modal-sep" />
            <div className="sub">مواضع الظهور ({occItems.length})</div>
            {occQuery.isPending ? (
              <p className="muted" aria-busy="true">
                جارٍ البحث عن مواضع الظهور...
              </p>
            ) : occQuery.isError ? (
              <div className="notice warm">
                {getErrorMessage(occQuery.error, 'تعذّر جلب مواضع الظهور')}
              </div>
            ) : occItems.length > 0 ? (
              <div className="stack">
                {occItems.map((it, idx) => (
                  <button
                    key={`${it.clause_pos}-${idx}`}
                    className="rowitem"
                    type="button"
                    onClick={() => {
                      onClose();
                      onJumpToClause(it.clause_pos);
                    }}
                  >
                    <div className="itemText">
                      <b>
                        البند {it.clause_pos + 1}: {it.clause_title}
                      </b>
                      <small>…{it.snippet}…</small>
                    </div>
                    <NextArrowIcon size={16} />
                  </button>
                ))}
              </div>
            ) : (
              <div className="muted" style={{ padding: 12 }}>
                لا توجد مواضع استخدام.
              </div>
            )}
          </div>

          <div className="matn-modal-foot">
            {!isFrozen ? (
              <>
                <button className="btn primary" type="submit" disabled={busy}>
                  {saveMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ'}
                </button>
                <button
                  className="btn outline redText"
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setFormError(null);
                    removeMutation.mutate();
                  }}
                >
                  {removeMutation.isPending ? 'جارٍ الحذف...' : 'حذف من النص'}
                </button>
              </>
            ) : null}
            <button className="btn outline" type="button" onClick={onClose} disabled={busy}>
              إغلاق
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
