import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { normalizeDepotDetail } from '../../../api/ceApi';
import type { CeDepotDetailResponse, CeWorkingCopySaveResult } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import {
  CheckCircleIcon,
  ClockIcon,
  CloseIcon,
  DownloadIcon,
  EyeIcon,
  HelpIcon,
  LinkIcon,
  ListIcon,
  WarnIcon,
} from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';
import { localDateInputValue } from '../../../lib/format';
import { fmtBytes, shortDate } from '../../../lib/format';

/* ------------------------------------------------------------------ ApproveDialog */
interface ApproveDialogProps {
  open: boolean;
  depotId: number;
  detail: CeDepotDetailResponse;
  onClose: () => void;
  onApplied: (view?: CeDepotDetailResponse, message?: string) => void;
}

export function ApproveDialog({
  open,
  depotId,
  detail,
  onClose,
  onApplied,
}: ApproveDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const signerRef = useRef<HTMLInputElement | null>(null);

  const [signer, setSigner] = useState('local');
  const [notes, setNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setSigner('local');
    setNotes('');
    setFormError(null);
  }, [open]);

  const downloadWcMutation = useMutation({
    mutationFn: () => api.downloadWorkingCopy(depotId),
    onSuccess: () => {
      onApplied(undefined, 'تم تحميل نسخة العمل المطابقة');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر تحميل نسخة العمل')),
  });

  const approveMutation = useMutation({
    mutationFn: () =>
      api.approve({
        depot_id: depotId,
        signer: signer.trim() || 'local',
        notes,
      }),
    onSuccess: (res) => {
      onApplied(
        res.view ? normalizeDepotDetail(res.view) : undefined,
        'تم اعتماد النسخة الموقّعة وتجميد المسوّدة ببصمة SHA-256',
      );
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر اعتماد المسوّدة')),
  });

  const busy = downloadWcMutation.isPending || approveMutation.isPending;

  useDialogFocusTrap({
    open,
    dialogRef,
    busy,
    onClose,
    initialFocusRef: signerRef,
  });

  if (!open) return null;

  const wc = detail.working_copy ?? {};
  const blocking = detail.readiness?.blocking ?? [];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setFormError(null);
    approveMutation.mutate();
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
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-approve-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-approve-title">
            <CheckCircleIcon size={18} />
            <span>اعتماد النسخة الموقّعة وتجميد المسوّدة</span>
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

        <form id="approveForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <div className="notice matn-followup-notice">
              سيقوم المحرك بتثبيت بصمة المستند وإنشاء إشهاد غير قابل للتعديل وتجميد المسوّدة، ثم
              تُفتح الفهرسة في السجل.
            </div>

            {!wc.up_to_date ? (
              <div className="notice warm matn-followup-notice">
                <strong>تنبيه نسخة العمل:</strong>{' '}
                {wc.reason || 'لم تُحمَّل نسخة العمل المطابقة بعد — حمّل نسخة العمل قبل الاعتماد.'}
              </div>
            ) : (
              <div className="notice matn-followup-notice">
                بصمة نسخة العمل مطابقة للمسوّدة الحالية (
                <span className="mono">{String(wc.downloaded_fingerprint || '').slice(0, 14)}…</span>).
              </div>
            )}

            {blocking.length > 0 ? (
              <div className="notice warm matn-followup-notice">
                <strong>عوائق الاعتماد الحالية:</strong>
                <ul style={{ margin: '6px 18px 0 0' }}>
                  {blocking.map((b, idx) => (
                    <li key={idx}>{b.message}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            <label className="formlabel">
              اسم الموقّع / المعتمد
              <input
                ref={signerRef}
                name="signer"
                required
                value={signer}
                onChange={(e) => setSigner(e.target.value)}
                disabled={busy}
              />
            </label>
            <label className="formlabel">
              ملاحظات الاعتماد
              <textarea
                name="notes"
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                disabled={busy}
              />
            </label>

            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            {!wc.up_to_date ? (
              <button
                className="btn outline"
                type="button"
                id="approveDownloadWcBtn"
                disabled={busy}
                onClick={() => downloadWcMutation.mutate()}
              >
                تحميل نسخة العمل الآن
              </button>
            ) : null}
            <button className="btn primary" type="submit" disabled={busy}>
              {approveMutation.isPending ? 'جارٍ الاعتماد...' : 'اعتماد وتجميد الآن'}
            </button>
            <button className="btn outline" type="button" onClick={onClose} disabled={busy}>
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ ReasonDialog (new revision) */
interface ReasonDialogProps {
  open: boolean;
  depotId: number;
  title: string;
  label: string;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

export function ReasonDialog({
  open,
  depotId,
  title,
  label,
  onClose,
  onApplied,
}: ReasonDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const [reason, setReason] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setReason('');
    setFormError(null);
  }, [open]);

  const revMutation = useMutation({
    mutationFn: () => api.openNewRevision(depotId, reason),
    onSuccess: (view) => {
      onApplied(view, 'تم فتح إصدار جديد للمسوّدة');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر فتح إصدار جديد')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: revMutation.isPending,
    onClose,
    initialFocusRef: textareaRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (revMutation.isPending || !reason.trim()) return;
    setFormError(null);
    revMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !revMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-reason-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-reason-title">
            <WarnIcon size={18} />
            <span>{title}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={revMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form id="reasonForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <label className="formlabel">
              {label}
              <textarea
                ref={textareaRef}
                name="reason"
                required
                value={reason}
                placeholder="اكتب سببًا واضحًا يُحفظ في سجل التدقيق…"
                onChange={(e) => setReason(e.target.value)}
                disabled={revMutation.isPending}
              />
            </label>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={revMutation.isPending}>
              {revMutation.isPending ? 'جارٍ التنفيذ...' : 'تأكيد'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={revMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ PreserveExternalWorkingCopyDialog */
interface PreserveExternalDialogProps {
  open: boolean;
  depotId: number;
  onClose: () => void;
  onPreserved: (res: CeWorkingCopySaveResult) => void;
}

export function PreserveExternalWorkingCopyDialog({
  open,
  depotId,
  onClose,
  onPreserved,
}: PreserveExternalDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const confirmBtnRef = useRef<HTMLButtonElement | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setFormError(null);
  }, [open]);

  const preserveMutation = useMutation({
    mutationFn: () => api.saveWorkingCopy(depotId, 'acte', { backupExternal: true }),
    onSuccess: (res) => {
      onPreserved(res);
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر حفظ النسخة الخارجية وتحديث العمل')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: preserveMutation.isPending,
    onClose,
    initialFocusRef: confirmBtnRef,
  });

  if (!open) return null;

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !preserveMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="matn-preserve-wc-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-preserve-wc-title">
            <WarnIcon size={18} />
            <span>تم اكتشاف تعديل خارجي</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={preserveMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <div className="stack">
            <p>اكتشف مَتْن أن ملف نسخة العمل عُدّل خارج البرنامج، غالبًا في Microsoft Word.</p>
            <p>لن يستبدل البرنامج هذا التعديل تلقائيًا.</p>
            <p>
              عند المتابعة، سيحفظ مَتْن نسخة مستقلة من الملف المعدّل بجانب نسخة العمل، ثم يحدّث
              نسخة العمل من بيانات المسوّدة الحالية.
            </p>
          </div>
          {formError ? (
            <div className="notice warm matn-followup-error" role="alert">
              {formError}
            </div>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={preserveMutation.isPending}
          >
            إلغاء
          </button>
          <button
            ref={confirmBtnRef}
            className="btn primary"
            type="button"
            data-preserve-external="1"
            disabled={preserveMutation.isPending}
            onClick={() => preserveMutation.mutate()}
          >
            {preserveMutation.isPending
              ? 'جارٍ الحفظ والتحديث...'
              : 'الاحتفاظ بنسخة خارجية والتحديث'}
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ ExportDialog */
interface ExportDialogProps {
  open: boolean;
  depotId: number;
  detail: CeDepotDetailResponse;
  onClose: () => void;
  onExported: (view?: CeDepotDetailResponse, message?: string) => void;
}

export function ExportDialog({
  open,
  depotId,
  detail,
  onClose,
  onExported,
}: ExportDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const firstBtnRef = useRef<HTMLButtonElement | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setModalError(null);
  }, [open]);

  const exportMutation = useMutation({
    mutationFn: async (tplKey: string) => {
      const res = await api.exportDocument(depotId, tplKey);
      const saved = await api.saveGeneratedFile(res.file.id);
      return { res, saved };
    },
    onSuccess: ({ res, saved }) => {
      if (saved.cancelled) {
        onExported(res.view, 'تم توليد وحفظ الملف في الخزنة');
        onClose();
        return;
      }
      onExported(res.view, `تم تصدير الملف: ${String(saved.filename || '')}`);
      onClose();
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر تصدير المستند')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: exportMutation.isPending,
    onClose,
    initialFocusRef: firstBtnRef,
  });

  if (!open) return null;

  const tpls = detail.export_templates ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !exportMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-export-modal-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-export-modal-title">
            <DownloadIcon size={18} />
            <span>تصدير مستند Word عبر المحرك</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={exportMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <p className="explain">
            تُحقن البيانات والبنود داخل القوالب الأصلية المحفوظة بايت-ببايت في Python.
          </p>
          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}
          <div className="stack">
            {tpls.map((t, idx) => (
              <button
                key={t.key}
                ref={idx === 0 ? firstBtnRef : undefined}
                className="rowitem"
                type="button"
                data-exp-key={t.key}
                disabled={exportMutation.isPending}
                onClick={() => exportMutation.mutate(t.key)}
              >
                <div className="itemText">
                  <b>{t.label}</b>
                  <small>
                    {t.group || ''} — <span className="mono">{t.key}.docx</span>
                  </small>
                </div>
                <DownloadIcon size={17} />
              </button>
            ))}
          </div>
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={exportMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ IntegrationDialog */
interface IntegrationDialogProps {
  open: boolean;
  depotId: number;
  kind: 'registration' | 'publication';
  onClose: () => void;
  onSaved: (view: CeDepotDetailResponse, message: string) => void;
}

export function IntegrationDialog({
  open,
  depotId,
  kind,
  onClose,
  onSaved,
}: IntegrationDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const refInputRef = useRef<HTMLInputElement | null>(null);

  const [refNo, setRefNo] = useState('');
  const [refDate, setRefDate] = useState(() => localDateInputValue());
  const [officeName, setOfficeName] = useState('');
  const [tax, setTax] = useState('0');
  const [note, setNote] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setRefNo('');
    setRefDate(localDateInputValue());
    setOfficeName('');
    setTax('0');
    setNote('');
    setFormError(null);
  }, [open, kind]);

  const isReg = kind === 'registration';

  const saveMutation = useMutation({
    mutationFn: () =>
      isReg
        ? api.recordRegistration({
            depot_id: depotId,
            ref_no: refNo,
            ref_date: refDate,
            office_name: officeName,
            tax: Number(tax || 0),
            note,
          })
        : api.recordPublication({
            depot_id: depotId,
            ref_no: refNo,
            ref_date: refDate,
            conservancy: officeName,
            tax: Number(tax || 0),
            note,
          }),
    onSuccess: (view) => {
      onSaved(view, 'تم تسجيل المرجع بنجاح');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر تسجيل المرجع')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: refInputRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveMutation.isPending) return;
    setFormError(null);
    saveMutation.mutate();
  }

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
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-integration-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-integration-title">
            <LinkIcon size={18} />
            <span>{isReg ? 'تسجيل مرجع التسجيل' : 'تسجيل مرجع الشهر العقاري'}</span>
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

        <form id="intForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <div className="ce-form-grid">
              <label className="formlabel">
                رقم المرجع *
                <input
                  ref={refInputRef}
                  name="ref_no"
                  required
                  value={refNo}
                  onChange={(e) => setRefNo(e.target.value)}
                  disabled={saveMutation.isPending}
                />
              </label>
              <label className="formlabel">
                التاريخ *
                <input
                  type="date"
                  name="ref_date"
                  required
                  value={refDate}
                  onChange={(e) => setRefDate(e.target.value)}
                  disabled={saveMutation.isPending}
                />
              </label>
              <label className="formlabel">
                {isReg ? 'مكتب التسجيل *' : 'المحافظة العقارية *'}
                <input
                  name="office_name"
                  required
                  value={officeName}
                  onChange={(e) => setOfficeName(e.target.value)}
                  disabled={saveMutation.isPending}
                />
              </label>
              <label className="formlabel">
                الرسوم (دج)
                <input
                  type="number"
                  step="0.01"
                  name="tax"
                  value={tax}
                  onChange={(e) => setTax(e.target.value)}
                  disabled={saveMutation.isPending}
                />
              </label>
            </div>
            <label className="formlabel">
              ملاحظة
              <textarea
                name="note"
                rows={2}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                disabled={saveMutation.isPending}
              />
            </label>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ المرجع'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={saveMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ DeliveryDialog */
interface DeliveryDialogProps {
  open: boolean;
  depotId: number;
  onClose: () => void;
  onSaved: (view: CeDepotDetailResponse, message: string) => void;
}

export function DeliveryDialog({ open, depotId, onClose, onSaved }: DeliveryDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const recipientRef = useRef<HTMLInputElement | null>(null);

  const [docKind, setDocKind] = useState('نسخة العقد');
  const [recipient, setRecipient] = useState('');
  const [refNo, setRefNo] = useState('');
  const [note, setNote] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setDocKind('نسخة العقد');
    setRecipient('');
    setRefNo('');
    setNote('');
    setFormError(null);
  }, [open]);

  const deliverMutation = useMutation({
    mutationFn: () =>
      api.deliver({
        depot_id: depotId,
        doc_kind: docKind,
        recipient,
        ref_no: refNo,
        note,
      }),
    onSuccess: (view) => {
      onSaved(view, 'تم تسجيل التسليم');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر تسجيل التسليم')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: deliverMutation.isPending,
    onClose,
    initialFocusRef: recipientRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (deliverMutation.isPending) return;
    setFormError(null);
    deliverMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !deliverMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-delivery-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-delivery-title">
            <CheckCircleIcon size={18} />
            <span>تسجيل تسليم الوثيقة</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={deliverMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form id="delivForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <div className="ce-form-grid">
              <label className="formlabel">
                نوع الوثيقة *
                <input
                  name="doc_kind"
                  required
                  value={docKind}
                  onChange={(e) => setDocKind(e.target.value)}
                  disabled={deliverMutation.isPending}
                />
              </label>
              <label className="formlabel">
                اسم المستلم *
                <input
                  ref={recipientRef}
                  name="recipient"
                  required
                  value={recipient}
                  onChange={(e) => setRecipient(e.target.value)}
                  disabled={deliverMutation.isPending}
                />
              </label>
              <label className="formlabel">
                رقم الوصل/المرجع
                <input
                  name="ref_no"
                  value={refNo}
                  onChange={(e) => setRefNo(e.target.value)}
                  disabled={deliverMutation.isPending}
                />
              </label>
            </div>
            <label className="formlabel">
              ملاحظة
              <textarea
                name="note"
                rows={2}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                disabled={deliverMutation.isPending}
              />
            </label>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={deliverMutation.isPending}>
              {deliverMutation.isPending ? 'جارٍ التسجيل...' : 'تسجيل التسليم'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={deliverMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ ReceiptHistoryDialog */
export function ReceiptHistoryDialog({
  open,
  depotId,
  deliveryId,
  onClose,
}: {
  open: boolean;
  depotId: number;
  deliveryId: number | null;
  onClose: () => void;
}) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const histQuery = useQuery({
    queryKey: ['ce', 'receipt_history', depotId, deliveryId],
    queryFn: () => api.receiptHistory(depotId, deliveryId as number),
    enabled: open && deliveryId != null,
    staleTime: 0,
  });

  useDialogFocusTrap({
    open: open && deliveryId != null,
    dialogRef,
    busy: false,
    onClose,
  });

  if (!open || deliveryId == null) return null;

  const rows = histQuery.data?.rows ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-receipt-hist-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-receipt-hist-title">
            <ClockIcon size={18} />
            <span>سجل طبعات وصل التسليم وبصماتها</span>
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
          {histQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ تحميل سجل الطبعات...
            </p>
          ) : histQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(histQuery.error, 'تعذّر تحميل سجل الطبعات')}
            </div>
          ) : rows.length > 0 ? (
            rows.map((r) => (
              <div className="ce-doc-row" key={`${r.print_no}-${r.at ?? ''}`}>
                <div>
                  <strong>
                    طبعة #{r.print_no} {r.reprint ? '(معادة)' : '(الأصل)'}
                  </strong>
                  <div className="muted">
                    {shortDate(r.at)} · {fmtBytes(r.bytes)}
                  </div>
                </div>
                <span className="mono">{String(r.sha256 || '').slice(0, 14)}…</span>
              </div>
            ))
          ) : (
            <div className="muted">لم يُطبع وصل لهذا التسليم بعد.</div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ SnapshotsDialog */
export function SnapshotsDialog({
  open,
  depotId,
  detail,
  isFrozen,
  onClose,
  onOpenDiff,
  onRestored,
}: {
  open: boolean;
  depotId: number;
  detail: CeDepotDetailResponse;
  isFrozen: boolean;
  onClose: () => void;
  onOpenDiff: (fromRev: number) => void;
  onRestored: (view: CeDepotDetailResponse, message: string) => void;
}) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setModalError(null);
  }, [open]);

  const restoreMutation = useMutation({
    mutationFn: (revision: number) => api.restoreSnapshot(depotId, revision),
    onSuccess: (view) => {
      onRestored(view, 'تمت استعادة اللقطة كإصدار جديد');
      onClose();
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر استعادة اللقطة')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: restoreMutation.isPending,
    onClose,
  });

  if (!open) return null;

  const snaps = detail.snapshots ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !restoreMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-snapshots-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-snapshots-title">
            <ClockIcon size={18} />
            <span>سجل لقطات المسوّدة والمقارنة</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={restoreMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}
          {snaps.length > 0 ? (
            <div className="stack">
              {snaps.map((s) => (
                <div className="rowitem" key={s.revision}>
                  <div className="itemText">
                    <b>
                      لقطة #{s.revision} {s.current ? '(الحالية)' : ''}
                    </b>
                    <small>
                      {s.reason || ''} · {shortDate(s.created_at)} · {s.chars ?? 0} حرف
                    </small>
                  </div>
                  <div className="inline" style={{ gap: 6 }}>
                    {!s.current ? (
                      <button
                        className="btn ghost small"
                        type="button"
                        data-diff-snap={s.revision}
                        disabled={restoreMutation.isPending}
                        onClick={() => onOpenDiff(s.revision)}
                      >
                        مقارنة الفروق
                      </button>
                    ) : null}
                    {!s.current && !isFrozen ? (
                      <button
                        className="btn outline small"
                        type="button"
                        data-restore-snap={s.revision}
                        disabled={restoreMutation.isPending}
                        onClick={() => restoreMutation.mutate(s.revision)}
                      >
                        استعادة
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="muted">لا توجد لقطات محفوظة بعد.</div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={restoreMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ SnapshotDiffDialog */
export function SnapshotDiffDialog({
  open,
  depotId,
  fromRev,
  onClose,
}: {
  open: boolean;
  depotId: number;
  fromRev: number | null;
  onClose: () => void;
}) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const diffQuery = useQuery({
    queryKey: ['ce', 'snapshot_diff', depotId, fromRev],
    queryFn: () => api.snapshotDiff(depotId, fromRev as number),
    enabled: open && fromRev != null,
    staleTime: 0,
  });

  useDialogFocusTrap({
    open: open && fromRev != null,
    dialogRef,
    busy: false,
    onClose,
  });

  if (!open || fromRev == null) return null;

  const diff = diffQuery.data;

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-snap-diff-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-snap-diff-title">
            <ClockIcon size={18} />
            <span>مقارنة الفروق: اللقطة #{fromRev} مقابل النسخة الحالية</span>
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
          {diffQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ احتساب الفروق...
            </p>
          ) : diffQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(diffQuery.error, 'تعذّر عرض مقارنة الفروق')}
            </div>
          ) : diff ? (
            <>
              <div className="ce-kpis">
                <div className="ce-kpi ok">
                  <span>مضاف</span>
                  <strong>{diff.summary.added}</strong>
                </div>
                <div className="ce-kpi warn">
                  <span>معدّل</span>
                  <strong>{diff.summary.modified}</strong>
                </div>
                <div className="ce-kpi">
                  <span>محذوف</span>
                  <strong>{diff.summary.removed}</strong>
                </div>
              </div>
              {diff.items.length > 0 ? (
                diff.items.map((it, idx) => (
                  <div className={`diff-box ${it.status}`} key={`${it.title}-${idx}`}>
                    <div className="diff-meta">
                      <strong>{it.title}</strong>
                      <span>
                        {it.status === 'added'
                          ? 'مضاف'
                          : it.status === 'removed'
                            ? 'محذوف'
                            : 'معدّل'}
                      </span>
                    </div>
                    <div className="diff-compare">
                      <div className="diff-col">
                        <strong>السابق</strong>
                        <div style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>
                          {it.before || '—'}
                        </div>
                      </div>
                      <div className="diff-col">
                        <strong>الحالي</strong>
                        <div style={{ whiteSpace: 'pre-wrap', fontSize: 13 }}>
                          {it.after || '—'}
                        </div>
                      </div>
                    </div>
                  </div>
                ))
              ) : (
                <div className="notice">
                  لا توجد فروق بين اللقطة #{fromRev} والنسخة الحالية.
                </div>
              )}
            </>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ RevisionsDialog */
export function RevisionsDialog({
  open,
  detail,
  onClose,
}: {
  open: boolean;
  detail: CeDepotDetailResponse;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogFocusTrap({ open, dialogRef, busy: false, onClose });
  if (!open) return null;

  const revs = detail.revisions ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-revisions-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-revisions-title">
            <ListIcon size={18} />
            <span>سجل الإصدارات والاعتمادات</span>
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
          {revs.length > 0 ? (
            <div className="stack">
              {revs.map((r) => (
                <div className="rowitem" key={r.revision_no}>
                  <div className="itemText">
                    <b>
                      الإصدار R{r.revision_no} {r.current ? '(الحالي)' : ''}{' '}
                      {r.frozen ? '· مقفول' : ''}
                    </b>
                    <small>
                      {r.reason || 'إصدار أول'} ·{' '}
                      {r.attestation ? `إشهاد: ${r.attestation}` : 'غير معتمد بعد'}
                    </small>
                  </div>
                  {r.docx_sha ? (
                    <span className="mono">{String(r.docx_sha).slice(0, 12)}…</span>
                  ) : null}
                </div>
              ))}
            </div>
          ) : (
            <div className="muted">لا توجد إصدارات مسجلة.</div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ PreviewReportForDepotDialog */
export function PreviewReportForDepotDialog({
  open,
  depotId,
  onClose,
}: {
  open: boolean;
  depotId: number;
  onClose: () => void;
}) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const reportQuery = useQuery({
    queryKey: ['ce', 'template_report_for_depot', depotId],
    queryFn: () => api.templateReportForDepot(depotId, 'acte'),
    enabled: open,
    staleTime: 0,
  });

  useDialogFocusTrap({ open, dialogRef, busy: false, onClose });
  if (!open) return null;

  const rep = reportQuery.data;
  const missing = rep?.missing_in_context ?? [];
  const unused = rep?.unused_tokens ?? [];
  const problems = rep?.structure_problems ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-preview-rep-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-preview-rep-title">
            <EyeIcon size={18} />
            <span>فحص القالب المرجعي (acte.docx) مقابل العقد النشط</span>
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
          {reportQuery.isPending ? (
            <p className="muted" aria-busy="true">
              جارٍ فحص قالب Word مقابل العقد النشط...
            </p>
          ) : reportQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(reportQuery.error, 'تعذّر فحص القالب')}
            </div>
          ) : rep ? (
            <>
              <div className="ce-kpis">
                <div className={`ce-kpi ${problems.length ? 'warn' : 'ok'}`}>
                  <span>سلامة بنية الكتل</span>
                  <strong>{problems.length ? `${problems.length} تنبيه` : 'سليمة'}</strong>
                </div>
                <div className={`ce-kpi ${missing.length ? 'warn' : 'ok'}`}>
                  <span>رموز بلا مصدر في العقد</span>
                  <strong>{missing.length}</strong>
                </div>
                <div className="ce-kpi">
                  <span>حقول غير مستعملة بالقالب</span>
                  <strong>{unused.length}</strong>
                </div>
              </div>
              {problems.length > 0 ? (
                <div className="notice warm">
                  {problems.map((p, idx) => (
                    <div key={idx}>• {p}</div>
                  ))}
                </div>
              ) : (
                <div className="notice">بنية حلقات وشروط القالب سليمة 100%.</div>
              )}
              {missing.length > 0 ? (
                <div className="notice warm" style={{ marginTop: 10 }}>
                  رموز غير مغطّاة بسياق هذا العقد: {missing.join('، ')}
                </div>
              ) : null}
              {unused.length > 0 ? (
                <div className="notice" style={{ marginTop: 10 }}>
                  قيم موجودة لكن القالب لا يذكرها: {unused.slice(0, 12).join('، ')}
                </div>
              ) : null}
            </>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ TimelineDialog */
export function TimelineDialog({
  open,
  detail,
  onClose,
}: {
  open: boolean;
  detail: CeDepotDetailResponse;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogFocusTrap({ open, dialogRef, busy: false, onClose });
  if (!open) return null;

  const items = detail.timeline ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-timeline-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-timeline-title">
            <ListIcon size={18} />
            <span>المسار الزمني وسلسلة التدقيق للملف</span>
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
          {items.length > 0 ? (
            items.map((t, idx) => (
              <div className="ce-doc-row" key={`${t.label}-${idx}`}>
                <div>
                  <strong>{t.label}</strong>
                  <div className="muted">{t.detail || ''}</div>
                </div>
                <span className="mono">{shortDate(t.at)}</span>
              </div>
            ))
          ) : (
            <div className="muted">لا توجد أحداث مسجلة بعد.</div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ AuthoringHelpDialog */
export function AuthoringHelpDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogFocusTrap({ open, dialogRef, busy: false, onClose });
  if (!open) return null;

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-help-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-help-title">
            <HelpIcon size={18} />
            <span>قواعد صياغة المحرك (contract-engine)</span>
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
          <div className="guide">
            <div>
              <h3>1. فتح البنود</h3>
              <p>
                اكتب <code># عنوان البند</code> في بداية السطر ليُفهرس تلقائيًا في اللوحة اليمنى.
              </p>
            </div>
            <div>
              <h3>2. المتغيرات التفاعلية</h3>
              <p>
                اكتب <code>[اسم المتغير]</code> داخل متن البند؛ تكرار الاسم نفسه يعني تعبئة موحدة
                لمرة واحدة.
              </p>
            </div>
            <div>
              <h3>3. الأنواع الدلالية (12 نوعًا)</h3>
              <p>
                اختر نوع كل متغير (مبلغ، تاريخ بالحروف، مساحة م²، شخص طبيعي…) من اللوحة اليسرى
                لتطبيق التحقق والكتابة بالحروف.
              </p>
            </div>
            <div>
              <h3>4. الديباجة والخاتمة</h3>
              <p>
                لا تكتب الديباجة ولا الخطوط المنقطة ولا «إثباتًا لما ذكر»؛ قالب Word الأصلي يتكفل
                بها حرفيًا.
              </p>
            </div>
          </div>
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose}>
            فهمت
          </button>
        </div>
      </div>
    </div>
  );
}
