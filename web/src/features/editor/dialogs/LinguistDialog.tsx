import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { normalizeDepotDetail } from '../../../api/ceApi';
import type { CeDepotDetailResponse } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, ScalesIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface LinguistDialogProps {
  open: boolean;
  depotId: number;
  isFrozen: boolean;
  onClose: () => void;
  onApplied: (view?: CeDepotDetailResponse, message?: string) => void;
}

export function LinguistDialog({
  open,
  depotId,
  isFrozen,
  onClose,
  onApplied,
}: LinguistDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [confirmSensitive, setConfirmSensitive] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const reportQuery = useQuery({
    queryKey: ['ce', 'linguist_analyze', depotId],
    queryFn: () => api.linguistAnalyze(depotId),
    enabled: open,
    staleTime: 0,
  });

  useEffect(() => {
    if (!open) return;
    setSelectedIds([]);
    setConfirmSensitive(false);
    setFormError(null);
  }, [open, depotId]);

  const applyMutation = useMutation({
    mutationFn: () => api.linguistApply(depotId, selectedIds, confirmSensitive),
    onSuccess: (res) => {
      onApplied(
        res.view ? normalizeDepotDetail(res.view) : undefined,
        `تم تطبيق ${res.applied} اقتراحات وحفظ لقطة إصدار`,
      );
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر تطبيق الاقتراحات اللغوية')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: applyMutation.isPending,
    onClose,
    initialFocusRef: closeBtnRef,
  });

  if (!open) return null;

  const report = reportQuery.data;

  const toggleId = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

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
        aria-labelledby="matn-linguist-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-linguist-title">
            <ScalesIcon size={18} />
            <span>المساعد اللغوي المحلي (حتمي — بدون AI)</span>
          </h2>
          <button
            ref={closeBtnRef}
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={applyMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          {reportQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ التحليل اللغوي المحلي...
            </p>
          ) : null}

          {reportQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(reportQuery.error, 'تعذّر تحليل المسوّدة')}
            </div>
          ) : null}

          {formError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {formError}
            </div>
          ) : null}

          {report ? (
            report.count > 0 ? (
              <>
                <p className="explain">
                  رُصدت <strong>{report.count}</strong> ملاحظة ({report.applicable_count} قابلة
                  للتطبيق، {report.sensitive_count} في بنود حساسة). لا يُطبَّق أي تعديل تلقائيًا.
                </p>
                <div id="lingList">
                  {report.suggestions.map((s) => (
                    <div key={s.id} className={`sugg-card${s.sensitive ? ' sensitive' : ''}`}>
                      <div className="sugg-head">
                        <strong>{s.title}</strong>
                        <span className={`ce-tag ${s.sensitive ? 'warn' : 'ok'}`}>
                          البند {s.clause_pos + 1}
                          {s.sensitive ? ' · حساس' : ''}
                        </span>
                      </div>
                      <div className="muted">{s.reason}</div>
                      {s.applicable && !isFrozen ? (
                        <label className="checkbox" style={{ marginTop: 8 }}>
                          <input
                            type="checkbox"
                            checked={selectedIds.includes(s.id)}
                            onChange={() => toggleId(s.id)}
                            disabled={applyMutation.isPending}
                          />
                          <span>اختيار هذا الاقتراح للتطبيق</span>
                        </label>
                      ) : null}
                    </div>
                  ))}
                </div>
                {report.sensitive_count > 0 && !isFrozen ? (
                  <label className="sens-confirm">
                    <input
                      type="checkbox"
                      checked={confirmSensitive}
                      onChange={(e) => setConfirmSensitive(e.target.checked)}
                      disabled={applyMutation.isPending}
                    />
                    <span>
                      أؤكد مراجعتي للتعديلات المقترحة على البنود الحساسة (أسماء، مبالغ، تواريخ،
                      مساحات).
                    </span>
                  </label>
                ) : null}
              </>
            ) : (
              <div className="notice">
                لا توجد ملاحظات ترقيم أو تكرار أو مطابقة في المسوّدة الحالية.
              </div>
            )
          ) : null}
        </div>

        <div className="matn-modal-foot">
          {report && report.applicable_count > 0 && !isFrozen ? (
            <button
              className="btn primary"
              type="button"
              disabled={applyMutation.isPending}
              onClick={() => {
                if (selectedIds.length === 0) {
                  setFormError('اختر اقتراحًا واحدًا على الأقل');
                  return;
                }
                setFormError(null);
                applyMutation.mutate();
              }}
            >
              {applyMutation.isPending ? 'جارٍ التطبيق...' : 'تطبيق المحدد'}
            </button>
          ) : null}
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={applyMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
