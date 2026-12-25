import { useEffect, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { normalizeDepotDetail } from '../../../api/ceApi';
import type { CeDepotDetailResponse, CeSigningRuleMeta } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, DateIcon, PlusIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';
import { localDateInputValue } from '../../../lib/format';

interface SigningRowState {
  uid: number;
  signed_at: string;
  party_label: string;
  note: string;
  is_designated: boolean;
}

interface SigningDatesDialogProps {
  open: boolean;
  depotId: number;
  detail: CeDepotDetailResponse;
  signingRules: CeSigningRuleMeta[];
  onClose: () => void;
  onApplied: (view?: CeDepotDetailResponse, message?: string) => void;
}

const DEFAULT_SIGNING_RULES: CeSigningRuleMeta[] = [
  { key: 'last', label: 'آخر تاريخ إمضاء' },
  { key: 'first', label: 'أول تاريخ إمضاء' },
  { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
];

export function SigningDatesDialog({
  open,
  depotId,
  detail,
  signingRules,
  onClose,
  onApplied,
}: SigningDatesDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const ruleSelectRef = useRef<HTMLSelectElement | null>(null);
  const nextUidRef = useRef(1);

  const [rows, setRows] = useState<SigningRowState[]>([]);
  const [selectedRule, setSelectedRule] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const rawItems = detail.signing?.dates ?? detail.signing_dates ?? [];
    setRows(
      rawItems.map((x) => ({
        uid: nextUidRef.current++,
        signed_at: x.signed_at || '',
        party_label: x.party_label || '',
        note: x.note || '',
        is_designated: Boolean(x.is_designated),
      })),
    );
    setSelectedRule(detail.depot.signing_date_rule || '');
    setFormError(null);
  }, [open, detail]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.setSigningDates({
        depot_id: depotId,
        items: rows.map((x) => ({
          signed_at: String(x.signed_at || '').trim(),
          party_label: String(x.party_label || '').trim(),
          note: String(x.note || '').trim(),
          is_designated: x.is_designated ? 1 : 0,
        })),
        rule: selectedRule,
      }),
    onSuccess: (res) => {
      onApplied(
        res.view ? normalizeDepotDetail(res.view) : undefined,
        'تم حفظ تواريخ الإمضاء وتحديث تاريخ العقد',
      );
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر حفظ تواريخ الإمضاء')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: ruleSelectRef,
  });

  if (!open) return null;

  const rules = signingRules.length > 0 ? signingRules : DEFAULT_SIGNING_RULES;
  const officeDefault = detail.signing?.office_default_rule || 'last';

  const updateRow = (uid: number, patch: Partial<SigningRowState>) => {
    setRows((prev) => prev.map((r) => (r.uid === uid ? { ...r, ...patch } : r)));
  };

  const setDesignated = (uid: number) => {
    setRows((prev) => prev.map((r) => ({ ...r, is_designated: r.uid === uid })));
  };

  const moveRow = (idx: number, delta: -1 | 1) => {
    setRows((prev) => {
      const targetIdx = idx + delta;
      if (targetIdx < 0 || targetIdx >= prev.length) return prev;
      const copy = [...prev];
      const temp = copy[targetIdx];
      copy[targetIdx] = copy[idx];
      copy[idx] = temp;
      return copy;
    });
  };

  const deleteRow = (uid: number) => {
    setRows((prev) => prev.filter((r) => r.uid !== uid));
  };

  const addRow = () => {
    setRows((prev) => [
      ...prev,
      {
        uid: nextUidRef.current++,
        signed_at: localDateInputValue(),
        party_label: '',
        note: '',
        is_designated: prev.length === 0,
      },
    ]);
  };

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
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-signing-dates-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-signing-dates-title">
            <DateIcon size={18} />
            <span>ترتيب تواريخ الإمضاء وتاريخ العقد</span>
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

        <div className="matn-modal-body" id="signingModalBody">
          <div className="notice matn-followup-notice">
            تُسجَّل تواريخ الإمضاء بالترتيب (1، 2، 3…) ويستخلص المحرك{' '}
            <strong>تاريخ العقد الرسمي</strong> تلقائيًا وفق القاعدة المحدّدة.
          </div>

          <label className="formlabel" style={{ marginBottom: 12 }}>
            قاعدة اختيار التاريخ لهذا العقد
            <select
              ref={ruleSelectRef}
              id="sdRuleSelect"
              value={selectedRule}
              onChange={(e) => setSelectedRule(e.target.value)}
              disabled={saveMutation.isPending}
            >
              <option value="">الافتراضي للمكتب ({officeDefault})</option>
              {rules.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>

          <div className="stack" style={{ gap: 8 }}>
            {rows.length > 0 ? (
              rows.map((it, idx) => (
                <div
                  key={it.uid}
                  className="ce-doc-row matn-signing-row"
                  data-sd-row={idx}
                >
                  <strong className="matn-signing-seq">{idx + 1}.</strong>
                  <label className="formlabel matn-signing-date">
                    التاريخ *
                    <input
                      type="date"
                      data-sd-field="signed_at"
                      value={it.signed_at}
                      required
                      disabled={saveMutation.isPending}
                      onChange={(e) => updateRow(it.uid, { signed_at: e.target.value })}
                    />
                  </label>
                  <label className="formlabel matn-signing-party">
                    الطرف الموقّع
                    <input
                      data-sd-field="party_label"
                      value={it.party_label}
                      placeholder="مثال: البائع"
                      disabled={saveMutation.isPending}
                      onChange={(e) => updateRow(it.uid, { party_label: e.target.value })}
                    />
                  </label>
                  <label className="formlabel matn-signing-note">
                    ملاحظة
                    <input
                      data-sd-field="note"
                      value={it.note}
                      placeholder="مكان أو صفة التوقيع"
                      disabled={saveMutation.isPending}
                      onChange={(e) => updateRow(it.uid, { note: e.target.value })}
                    />
                  </label>
                  <label className="checkbox matn-signing-radio">
                    <input
                      type="radio"
                      name="sdDesignated"
                      data-sd-field="is_designated"
                      checked={it.is_designated}
                      disabled={saveMutation.isPending}
                      onChange={() => setDesignated(it.uid)}
                    />
                    <span>معيّن</span>
                  </label>
                  <div className="inline matn-signing-actions">
                    <button
                      className="btn ghost small"
                      type="button"
                      data-sd-up={idx}
                      disabled={saveMutation.isPending || idx === 0}
                      onClick={() => moveRow(idx, -1)}
                      aria-label={`تحريك التاريخ ${idx + 1} لأعلى`}
                    >
                      ↑
                    </button>
                    <button
                      className="btn ghost small"
                      type="button"
                      data-sd-down={idx}
                      disabled={saveMutation.isPending || idx === rows.length - 1}
                      onClick={() => moveRow(idx, 1)}
                      aria-label={`تحريك التاريخ ${idx + 1} لأسفل`}
                    >
                      ↓
                    </button>
                    <button
                      className="btn ghost small redText"
                      type="button"
                      data-sd-del={idx}
                      disabled={saveMutation.isPending}
                      onClick={() => deleteRow(it.uid)}
                    >
                      حذف
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <div className="muted" style={{ padding: '10px 0' }}>
                لا توجد تواريخ إمضاء بعد. أضف أول تاريخ أدناه.
              </div>
            )}
          </div>

          <div style={{ marginTop: 12 }}>
            <button
              className="btn outline small"
              type="button"
              id="addSdRowBtn"
              disabled={saveMutation.isPending}
              onClick={addRow}
            >
              <PlusIcon size={14} />
              <span>إضافة تاريخ إمضاء</span>
            </button>
          </div>

          {formError ? (
            <div className="notice warm matn-followup-error" role="alert">
              {formError}
            </div>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn primary"
            type="button"
            id="saveSigningDatesBtn"
            disabled={saveMutation.isPending}
            onClick={() => {
              setFormError(null);
              saveMutation.mutate();
            }}
          >
            {saveMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ تواريخ الإمضاء'}
          </button>
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={saveMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
