import { useEffect, useRef, useState, type FormEvent } from 'react';
import type { PickedFileResult } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { fmtBytes } from '../../lib/format';
import { CheckCircleIcon, CloseIcon, DownloadIcon, ListIcon, SaveIcon } from '../Icons';
import { useDialogFocusTrap } from './useDialogFocusTrap';

interface BackupDialogProps {
  open: boolean;
  selectedDepotId: number | null;
  onClose: () => void;
}

export function BackupDialog({ open, selectedDepotId, onClose }: BackupDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const createBtnRef = useRef<HTMLButtonElement | null>(null);
  const cebPassRef = useRef<HTMLInputElement | null>(null);

  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<{ kind: 'ok' | 'warn'; text: string } | null>(
    null,
  );
  const [pendingCebFile, setPendingCebFile] = useState<PickedFileResult | null>(null);
  const [cebPassphrase, setCebPassphrase] = useState('');

  useEffect(() => {
    if (open) {
      setBusy(false);
      setModalError(null);
      setStatusNotice(null);
      setPendingCebFile(null);
      setCebPassphrase('');
    }
  }, [open]);

  useEffect(() => {
    if (pendingCebFile && cebPassRef.current) {
      cebPassRef.current.focus();
    }
  }, [pendingCebFile]);

  useDialogFocusTrap({
    open,
    dialogRef,
    busy,
    onClose,
    initialFocusRef: createBtnRef,
  });

  if (!open) return null;

  async function handleCreateBackup() {
    setModalError(null);
    setBusy(true);
    try {
      const dest = await api.adapter.pickSaveFile({
        suggestedName: 'matn-contract-engine-backup.ceb',
        filter: 'نسخة مَتْن الاحتياطية (*.ceb *.zip)',
      });
      if (dest === null) return;
      const res = await api.backupCreate(dest || '');
      if (res.staged_rel) {
        await api.adapter.triggerStagedDownload(res.staged_rel);
      }
      if (res.info?.warning) {
        setStatusNotice({ kind: 'warn', text: res.info.warning });
      } else {
        setStatusNotice({
          kind: 'ok',
          text: `تم إنشاء النسخة المشفّرة (${fmtBytes(res.bytes)})`,
        });
      }
    } catch (err) {
      setModalError(getErrorMessage(err, 'تعذّر إنشاء النسخة الاحتياطية'));
    } finally {
      setBusy(false);
    }
  }

  async function handlePickVerifyBackup() {
    setModalError(null);
    setBusy(true);
    try {
      const picked = await api.adapter.pickOpenFile({
        caption: 'اختر ملف النسخة الاحتياطية للفحص',
        accept: '.zip,.ceb,application/zip',
        filter: 'نسخة احتياطية (*.zip *.ceb)',
      });
      if (!picked) return;

      if (String(picked.filename || '').toLowerCase().endsWith('.ceb')) {
        setPendingCebFile(picked);
        setCebPassphrase('');
        return;
      }

      const res = await api.backupVerify(picked.source_path);
      setStatusNotice({
        kind: 'ok',
        text: `اجتازت النسخة فحص الاستعادة المعزولة (${res.entries} عنصر · ${fmtBytes(res.bytes)} · SHA-256: ${res.sha256.slice(0, 16)}…)`,
      });
    } catch (err) {
      setModalError(getErrorMessage(err, 'تعذّر فحص النسخة الاحتياطية'));
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitCebCheck(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pendingCebFile) return;
    setModalError(null);
    setBusy(true);
    try {
      const res = await api.backupRestoreCheck(pendingCebFile.source_path, cebPassphrase);
      setStatusNotice({
        kind: 'ok',
        text: `نجح اختبار الاستعادة المعزولة للنسخة المشفّرة (${res.report?.files ?? 0} ملف)`,
      });
      setPendingCebFile(null);
      setCebPassphrase('');
    } catch (err) {
      setModalError(getErrorMessage(err, 'فشل التحقق من استعادة النسخة المشفّرة'));
    } finally {
      setBusy(false);
    }
  }

  async function handleAuditExport() {
    setModalError(null);
    setBusy(true);
    try {
      const dest = await api.adapter.pickSaveFile({
        suggestedName: 'matn-audit-export.json',
        filter: 'سجل التدقيق (*.json)',
      });
      if (dest === null) return;
      const res = await api.auditExport(dest || '', selectedDepotId);
      if (res.staged_rel) {
        await api.adapter.triggerStagedDownload(res.staged_rel);
      }
      setStatusNotice({ kind: 'ok', text: 'تم تصدير سجل التدقيق' });
    } catch (err) {
      setModalError(getErrorMessage(err, 'تعذّر تصدير سجل التدقيق'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-backup-modal-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-backup-modal-title">
            <SaveIcon size={19} />
            <span>النسخ الاحتياطي وتصدير سجل التدقيق</span>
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

        <div className="matn-modal-body">
          <p className="explain">
            تُنشأ النسخة مباشرةً من محرك Python (<code>engine.backup()</code>) وتشمل قاعدة البيانات
            والخزنة وبصمة التحقق SHA-256.
          </p>

          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}

          <div className="stack">
            <button
              ref={createBtnRef}
              className="rowitem"
              type="button"
              onClick={() => void handleCreateBackup()}
              disabled={busy}
            >
              <div className="itemText">
                <b>إنشاء وتنزيل نسخة احتياطية كاملة</b>
                <small>نسخة مشفّرة عند تفعيل الخزنة، وإلا ZIP غير مشفّر</small>
              </div>
              <DownloadIcon size={17} />
            </button>

            <button
              className="rowitem"
              type="button"
              onClick={() => void handlePickVerifyBackup()}
              disabled={busy}
            >
              <div className="itemText">
                <b>فحص سلامة ملف نسخة احتياطية</b>
                <small>التحقق من البنية وبصمة SHA-256</small>
              </div>
              <CheckCircleIcon size={17} />
            </button>

            <button
              className="rowitem"
              type="button"
              onClick={() => void handleAuditExport()}
              disabled={busy}
            >
              <div className="itemText">
                <b>تصدير سجل التدقيق الكامل (JSON)</b>
                <small>سلسلة البصمات والأسباب والإصدارات</small>
              </div>
              <ListIcon size={17} />
            </button>
          </div>

          {pendingCebFile ? (
            <form className="matn-ceb-prompt" onSubmit={(e) => void handleSubmitCebCheck(e)}>
              <label className="formlabel" htmlFor="matn-ceb-passphrase-input">
                أدخل عبارة مرور النسخة المشفّرة للتحقق من الاستعادة ({pendingCebFile.filename})
                <input
                  ref={cebPassRef}
                  id="matn-ceb-passphrase-input"
                  type="password"
                  value={cebPassphrase}
                  onChange={(event) => setCebPassphrase(event.target.value)}
                  disabled={busy}
                />
              </label>
              <div className="inline" style={{ gap: 8, marginTop: 8 }}>
                <button className="btn primary small" type="submit" disabled={busy}>
                  {busy ? 'جارٍ الفحص...' : 'فحص الاستعادة'}
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    setPendingCebFile(null);
                    setCebPassphrase('');
                  }}
                >
                  إلغاء
                </button>
              </div>
            </form>
          ) : null}

          {statusNotice ? (
            <div
              className={
                statusNotice.kind === 'warn'
                  ? 'notice warm matn-backup-result'
                  : 'notice matn-backup-result'
              }
              role="status"
            >
              {statusNotice.text}
            </div>
          ) : null}
        </div>

        <div className="matn-modal-foot">
          <button className="btn outline" type="button" onClick={onClose} disabled={busy}>
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
