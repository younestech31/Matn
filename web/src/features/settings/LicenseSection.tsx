import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeLicenseInfo } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { ConfirmDeleteDialog } from '../../components/dialogs/ConfirmDeleteDialog';
import { CheckCircleIcon, DownloadIcon, ScalesIcon, UploadIcon } from '../../components/Icons';
import { shortDate } from '../../lib/format';

interface LicenseSectionProps {
  license: CeLicenseInfo;
  onNotify: (kind: 'ok' | 'error', message: string) => void;
}

function licenseBadge(status?: string): { cls: string; label: string } {
  switch (status) {
    case 'active':
      return { cls: 'ok', label: 'نشط' };
    case 'unlicensed':
      return { cls: 'warn', label: 'غير مفعّل' };
    case 'expired':
      return { cls: 'bad', label: 'منتهٍ' };
    case 'transferred':
      return { cls: 'warn', label: 'منقول' };
    case 'device_mismatch':
      return { cls: 'bad', label: 'جهاز مختلف' };
    case 'crypto_unavailable':
      return { cls: 'warn', label: 'التحقق غير متاح' };
    default:
      return { cls: 'bad', label: 'غير صالح' };
  }
}

function editionLabel(edition?: string): string {
  switch (String(edition ?? '').toLowerCase()) {
    case 'qa':
      return 'اختبار داخلي (QA)';
    case 'trial':
      return 'تجريبي (Trial)';
    case 'commercial':
      return 'تجاري (Commercial)';
    default:
      return edition || '—';
  }
}

export function LicenseSection({ license, onNotify }: LicenseSectionProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();

  const [licenseText, setLicenseText] = useState('');
  const [fileHint, setFileHint] = useState('أو الصق نص التوقيع JSON أدناه');
  const [confirmDeactivateOpen, setConfirmDeactivateOpen] = useState(false);

  const badge = licenseBadge(license.status);

  async function invalidateLicenseQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.licenseStatus() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
    ]);
  }

  const exportReqMutation = useMutation({
    mutationFn: async () => {
      const code = license.device_code || 'device';
      const dest = await api.adapter.pickSaveFile({
        suggestedName: `matn-activation-request-${code}.json`,
        filter: 'طلب تفعيل مَتْن (*.json)',
      });
      if (dest === null) return { cancelled: true as const };
      const res = await api.exportActivationRequest(dest || '');
      if (res.request_file?.staged_rel) {
        await api.adapter.triggerStagedDownload(res.request_file.staged_rel);
      }
      return { cancelled: false as const };
    },
    onSuccess: (res) => {
      if (!res.cancelled) {
        onNotify('ok', 'تم تصدير ملف طلب التفعيل');
      }
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تصدير طلب التفعيل'));
    },
  });

  const activateFileMutation = useMutation({
    mutationFn: async () => {
      const picked = await api.adapter.pickOpenFile({
        caption: 'اختر ملف الترخيص',
        accept: '.lic,.json,.dat,.txt',
        filter: 'ملفات الترخيص (*.lic *.json *.dat *.txt)',
      });
      if (!picked) return null;
      setFileHint(`تم تحميل: ${picked.filename}`);
      await api.activateLicenseFile(picked.source_path);
      return picked.filename;
    },
    onSuccess: async (filename) => {
      if (!filename) return;
      await invalidateLicenseQueries();
      onNotify('ok', 'تم تفعيل ترخيص الجهاز بنجاح');
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تفعيل ملف الترخيص'));
    },
  });

  const activateTextMutation = useMutation({
    mutationFn: (content: string) => api.activateLicense(content),
    onSuccess: async () => {
      setLicenseText('');
      await invalidateLicenseQueries();
      onNotify('ok', 'تم تفعيل ترخيص الجهاز بنجاح');
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تفعيل الترخيص'));
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: async () => {
      // Pick the receipt destination FIRST: cancelling must never deactivate anything.
      const dest = await api.adapter.pickSaveFile({
        suggestedName: 'matn-transfer-receipt.json',
        filter: 'وصل نقل الترخيص (*.json)',
      });
      if (dest === null) return { cancelled: true as const };
      const res = await api.deactivateLicense(dest || '');
      if (res.receipt_file?.staged_rel) {
        await api.adapter.triggerStagedDownload(res.receipt_file.staged_rel);
      }
      return { cancelled: false as const };
    },
    onSuccess: async (res) => {
      setConfirmDeactivateOpen(false);
      if (res.cancelled) return;
      await invalidateLicenseQueries();
      onNotify('ok', 'تم إلغاء تفعيل الترخيص وتنزيل وصل النقل');
    },
    onError: (err) => {
      setConfirmDeactivateOpen(false);
      onNotify('error', getErrorMessage(err, 'تعذّر إلغاء تفعيل الترخيص'));
    },
  });

  async function copyValue(value: string, successLabel: string, fallbackPrefix: string) {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
        onNotify('ok', successLabel);
        return;
      }
    } catch {
      /* ignore clipboard denial */
    }
    onNotify('ok', `${fallbackPrefix}: ${value}`);
  }

  function handleActivateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = licenseText.trim();
    if (!trimmed) {
      onNotify('error', 'اختر ملف ترخيص أو الصق محتواه أولًا');
      return;
    }
    activateTextMutation.mutate(trimmed);
  }

  const busy =
    exportReqMutation.isPending ||
    activateFileMutation.isPending ||
    activateTextMutation.isPending ||
    deactivateMutation.isPending;

  return (
    <section className="ce-card matn-settings-section" id="settingsLicenseSection">
      <div className="ce-card-head">
        <h2>
          <ScalesIcon size={18} />
          <span>ترخيص الجهاز (بدون اتصال)</span>
        </h2>
        <div className="inline" style={{ gap: 6 }}>
          {license.enforcement_paused ? (
            <>
              <span className="ce-tag ok" id="licPausedTag">
                مجمّد مؤقتًا (نسخة تجريبية)
              </span>
              {license.licensed ? (
                <span className="ce-tag ok" id="licStatusTag">
                  نشط
                </span>
              ) : null}
            </>
          ) : (
            <>
              <span
                className={
                  license.enforced ? (license.licensed ? 'ce-tag ok' : 'ce-tag warn') : 'ce-tag'
                }
              >
                {license.enforced ? 'حماية الترخيص مفروضة' : 'بوابة التطوير'}
              </span>
              <span className={`ce-tag ${badge.cls}`} id="licStatusTag">
                {badge.label}
              </span>
            </>
          )}
        </div>
      </div>

      <p className="explain">
        يُربط الترخيص ببصمة هذا الجهاز فقط باستخدام توقيع Ed25519 دون اتصال بالإنترنت، ويُحفظ خارج
        مجلد قاعدة البيانات.
      </p>

      {license.enforcement_paused ? (
        <div className="notice matn-settings-notice" id="licPausedNotice">
          <strong>الترخيص مجمّد مؤقتًا لهذه النسخة التجريبية:</strong> جميع خصائص البرنامج (التصدير
          الرسمي، PDF، الوصولات، والأرشفة) مفتوحة بحرية للتجربة دون الحاجة إلى كود أو ملف تفعيل.
        </div>
      ) : license.enforced ? (
        <div
          className={license.licensed ? 'notice matn-settings-notice' : 'notice warm matn-settings-notice'}
        >
          {license.licensed
            ? 'الترخيص نشط ومفعل: التصدير الرسمي وإصدار PDF ووصولات التسليم وحزم الأرشيف متاحة.'
            : 'بوابة الترخيص مفعّلة: التصدير الرسمي وPDF ووصولات التسليم والأرشفة مقيّدة حتى تفعيل ترخيص صالح لهذا الجهاز.'}
        </div>
      ) : null}

      <div className="ce-doc-row">
        <div>
          <strong>رمز بصمة هذا الجهاز (للعرض السريع)</strong>
          <div className="muted">
            رمز مختصر للتعريف — لإصدار الترخيص صدّر ملف طلب التفعيل أو أرسل معرّف الجهاز الكامل
            أدناه
          </div>
        </div>
        <div className="inline matn-lic-actions">
          <code className="mono matn-code-chip" id="licDeviceCode" dir="ltr">
            {license.device_code || '—'}
          </code>
          <button
            className="btn outline small"
            type="button"
            disabled={!license.device_code}
            onClick={() =>
              void copyValue(license.device_code || '', 'تم نسخ رمز الجهاز', 'رمز الجهاز')
            }
          >
            نسخ الرمز
          </button>
          <button
            className="btn primary small"
            type="button"
            disabled={busy}
            onClick={() => exportReqMutation.mutate()}
          >
            <DownloadIcon size={14} />
            <span>تصدير طلب التفعيل (.json)</span>
          </button>
        </div>
      </div>

      <div className="ce-doc-row">
        <div>
          <strong>معرّف الجهاز الكامل (device_id — 64 hex)</strong>
          <div className="muted">المعرّف الكامل المطلوب لتوقيع الترخيص دون اتصال</div>
        </div>
        <div className="inline matn-lic-actions matn-lic-id-wrap">
          <code className="mono matn-code-chip matn-code-id" id="licDeviceIdFull" dir="ltr">
            {license.device_id || '—'}
          </code>
          <button
            className="btn outline small"
            type="button"
            disabled={!license.device_id}
            onClick={() =>
              void copyValue(
                license.device_id || '',
                'تم نسخ معرّف الجهاز الكامل',
                'معرّف الجهاز',
              )
            }
          >
            نسخ المعرّف الكامل
          </button>
        </div>
      </div>

      {license.license_id ? (
        <div className="ce-doc-row">
          <span>رقم الترخيص / المكتب</span>
          <span className="mono" dir="ltr">
            {license.license_id}
            {license.office_name ? ` — ${license.office_name}` : ''}
          </span>
        </div>
      ) : null}

      {license.edition ? (
        <div className="ce-doc-row">
          <span>نوع الترخيص / الصلاحية</span>
          <span id="licEditionSummary">
            {editionLabel(license.edition)}
            {license.expires_at ? ` · ينتهي في ${shortDate(license.expires_at)}` : ' · ترخيص دائم'}
            {license.max_devices
              ? ` · أجهزة مسجّلة في البيان: ${license.max_devices} (وصفي)`
              : ''}
          </span>
        </div>
      ) : null}

      {license.error ? (
        <div className="notice warm matn-settings-error">{license.error}</div>
      ) : null}

      <form className="matn-lic-form" onSubmit={handleActivateSubmit}>
        <div className="inline matn-lic-file-row">
          <button
            className="btn outline small"
            type="button"
            disabled={busy}
            onClick={() => activateFileMutation.mutate()}
          >
            <UploadIcon size={14} />
            <span>اختيار ملف ترخيص (.lic / .json)</span>
          </button>
          <span className="muted matn-lic-file-hint">{fileHint}</span>
        </div>

        <label className="formlabel" htmlFor="licContentInput">
          محتوى ملف الترخيص الموقع
          <textarea
            id="licContentInput"
            name="content"
            rows={3}
            dir="ltr"
            placeholder='{"alg":"ed25519","payload":{...},"signature_b64":"..."}'
            value={licenseText}
            onChange={(event) => setLicenseText(event.target.value)}
            disabled={busy}
          />
        </label>

        <div className="inline" style={{ gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
          <button className="btn primary small" type="submit" disabled={busy}>
            <CheckCircleIcon size={15} />
            <span>تفعيل الترخيص على هذا الجهاز</span>
          </button>

          {license.status === 'active' ? (
            <button
              className="btn outline small redText"
              type="button"
              disabled={busy}
              onClick={() => setConfirmDeactivateOpen(true)}
            >
              إلغاء التفعيل للنقل إلى جهاز آخر
            </button>
          ) : null}
        </div>
      </form>

      <ConfirmDeleteDialog
        open={confirmDeactivateOpen}
        title="إلغاء تفعيل الترخيص"
        message="هل تريد إلغاء تفعيل الترخيص على هذا الجهاز وإصدار وصل النقل؟"
        confirmLabel="إلغاء التفعيل وإصدار الوصل"
        busyLabel="جارٍ التنفيذ..."
        tone="danger"
        busy={deactivateMutation.isPending}
        onCancel={() => setConfirmDeactivateOpen(false)}
        onConfirm={() => deactivateMutation.mutate()}
      />
    </section>
  );
}
