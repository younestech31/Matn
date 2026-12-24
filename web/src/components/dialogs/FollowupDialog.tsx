import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeFollowupKind } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { shortDate } from '../../lib/format';
import { CloseIcon, UsersIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface FollowupDialogProps {
  open: boolean;
  depotId: number | null;
  onClose: () => void;
  onSaved: () => void;
}

/**
 * Accessible follow-up modal matching openFollowupModal in web/js/views/modals.js.
 * Reads depot_detail and appends immutable follow-up records through Python log_followup.
 */
export function FollowupDialog({ open, depotId, onClose, onSaved }: FollowupDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const contactRef = useRef<HTMLInputElement | null>(null);

  const [kind, setKind] = useState<CeFollowupKind>('call');
  const [contact, setContact] = useState('');
  const [nextActionAt, setNextActionAt] = useState('');
  const [channel, setChannel] = useState('هاتف');
  const [note, setNote] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const activeDepotId = open ? depotId : null;

  const detailQuery = useQuery({
    queryKey: ceQueryKeys.depotDetail(activeDepotId ?? -1),
    queryFn: () => api.depotDetail(activeDepotId as number),
    enabled: open && activeDepotId != null,
    staleTime: 0,
  });

  const logMutation = useMutation({
    mutationFn: () =>
      api.logFollowup({
        depot_id: activeDepotId as number,
        kind,
        contact,
        note,
        next_action_at: nextActionAt,
        channel,
      }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
        activeDepotId != null
          ? queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotDetail(activeDepotId) })
          : Promise.resolve(),
      ]);
      onSaved();
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'تعذّر تسجيل المتابعة'));
    },
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: logMutation.isPending,
    onClose,
  });

  useEffect(() => {
    if (!open) return;
    setKind('call');
    setContact('');
    setNextActionAt('');
    setChannel('هاتف');
    setNote('');
    setFormError(null);
  }, [open, activeDepotId]);

  useEffect(() => {
    if (!open || !detailQuery.isSuccess) return;
    setContact(detailQuery.data.depot.party1 ?? '');
  }, [open, detailQuery.isSuccess, detailQuery.data?.depot.id, detailQuery.data?.depot.party1]);

  if (!open || activeDepotId == null) return null;

  const detail = detailQuery.data;
  const history = detail?.followups ?? [];
  const docsLabel = detail?.docs_completeness?.label || 'لا توجد وثائق مرفقة';

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (logMutation.isPending || activeDepotId == null) return;
    setFormError(null);
    logMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !logMutation.isPending) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-followup-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-followup-title">
            <UsersIcon size={18} />
            <span>
              {detail ? `متابعة الملف #${detail.depot.ref_no}` : `متابعة الملف #${activeDepotId}`}
            </span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={logMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          {detailQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ تحميل سجل المتابعة...
            </p>
          ) : null}

          {detailQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(detailQuery.error, 'تعذّر تحميل تفاصيل الملف')}
            </div>
          ) : null}

          {detailQuery.isSuccess ? (
            <>
              <div className="notice matn-followup-notice">
                حالة الوثائق (مؤشر معلوماتي): <strong>{docsLabel}</strong>
              </div>

              <form id="matnFollowupForm" onSubmit={handleSubmit}>
                <div className="ce-form-grid">
                  <label className="formlabel">
                    النوع
                    <select
                      name="kind"
                      value={kind}
                      onChange={(e) => setKind(e.target.value as CeFollowupKind)}
                      disabled={logMutation.isPending}
                    >
                      <option value="call">اتصال هاتفي</option>
                      <option value="visit">زيارة</option>
                      <option value="sms">رسالة نصية</option>
                      <option value="note">ملاحظة</option>
                    </select>
                  </label>
                  <label className="formlabel">
                    جهة الاتصال
                    <input
                      ref={contactRef}
                      name="contact"
                      value={contact}
                      onChange={(e) => setContact(e.target.value)}
                      disabled={logMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    موعد المتابعة القادم
                    <input
                      type="date"
                      name="next_action_at"
                      value={nextActionAt}
                      onChange={(e) => setNextActionAt(e.target.value)}
                      disabled={logMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    القناة
                    <input
                      name="channel"
                      value={channel}
                      onChange={(e) => setChannel(e.target.value)}
                      disabled={logMutation.isPending}
                    />
                  </label>
                </div>

                <label className="formlabel matn-followup-note">
                  ملاحظات المتابعة
                  <textarea
                    name="note"
                    rows={2}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    disabled={logMutation.isPending}
                  />
                </label>

                {formError ? (
                  <div className="notice warm matn-followup-error" role="alert">
                    {formError}
                  </div>
                ) : null}

                <div className="matn-followup-submit">
                  <button
                    className="btn primary small"
                    type="submit"
                    disabled={logMutation.isPending}
                  >
                    {logMutation.isPending ? 'جارٍ الحفظ...' : 'إضافة سجل متابعة'}
                  </button>
                </div>
              </form>

              <hr className="matn-modal-sep" />
              <div className="sub">السجل ({history.length})</div>
              {history.length > 0 ? (
                <div className="matn-followup-list">
                  {history.map((item, idx) => (
                    <div
                      className="ce-doc-row"
                      key={item.id ?? `${item.kind}-${item.created_at ?? idx}`}
                    >
                      <div>
                        <strong>
                          {item.kind} — {item.contact || ''}
                        </strong>
                        {item.note ? <div className="muted">{item.note}</div> : null}
                      </div>
                      <span className="mono">{shortDate(item.created_at)}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="muted">لا توجد متابعات مسجلة بعد.</div>
              )}
            </>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          {detailQuery.isError ? (
            <button
              className="btn outline"
              type="button"
              onClick={() => void detailQuery.refetch()}
            >
              إعادة المحاولة
            </button>
          ) : null}
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={logMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
