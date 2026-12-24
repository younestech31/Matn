import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type {
  CeMetaResponse,
  CeOfficeIdentity,
  CeSigningRuleMeta,
} from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { BackupDialog } from '../../components/dialogs/BackupDialog';
import { RotatePassphraseDialog } from '../../components/dialogs/RotatePassphraseDialog';
import { TemplateReportDialog } from '../../components/dialogs/TemplateReportDialog';
import { UnlockVaultDialog } from '../../components/dialogs/UnlockVaultDialog';
import {
  CheckCircleIcon,
  ClockIcon,
  HouseIcon,
  ListIcon,
  SaveIcon,
} from '../../components/Icons';
import { fmtBytes, shortDate } from '../../lib/format';
import { useAppState } from '../../state/appState';
import { DocsPolicySection } from './DocsPolicySection';
import { LibrarySection } from './LibrarySection';
import { LicenseSection } from './LicenseSection';
import { SecuritySection } from './SecuritySection';

interface SettingsProps {
  meta?: CeMetaResponse;
}

const DEFAULT_SIGNING_RULES: CeSigningRuleMeta[] = [
  { key: 'last', label: 'آخر تاريخ إمضاء' },
  { key: 'first', label: 'أول تاريخ إمضاء' },
  { key: 'designated', label: 'التاريخ المعيّن (المحدَّد)' },
];

function emptyOfficeForm(): CeOfficeIdentity {
  return {
    name_ar: '',
    name_fr: '',
    addr_ar: '',
    addr_fr: '',
    wilaya: '',
    baladia: '',
    tasjil_office: '',
    tel: '',
    fax: '',
    mail: '',
  };
}

/**
 * Settings & Audit screen migrated from web/js/views/settings.js and openBackupModal.
 * Office identity validation, Ed25519 licensing, vault encryption, backup verification,
 * document policies, and template inspection remain strictly in Python.
 */
export function Settings({ meta }: SettingsProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { state, dispatch } = useAppState();
  const rootRef = useRef<HTMLDivElement | null>(null);

  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; message: string } | null>(null);
  const [officeForm, setOfficeForm] = useState<CeOfficeIdentity>(emptyOfficeForm);
  const [staleDays, setStaleDays] = useState('7');
  const [reminderDays, setReminderDays] = useState('3');
  const [defaultChannel, setDefaultChannel] = useState('هاتف');
  const [signingRule, setSigningRule] = useState('last');

  const [backupOpen, setBackupOpen] = useState(false);
  const [unlockOpen, setUnlockOpen] = useState(false);
  const [rotateOpen, setRotateOpen] = useState(false);
  const [reportModal, setReportModal] = useState<{
    key: string;
    report: Record<string, unknown>;
  } | null>(null);

  const settingsQuery = useQuery({
    queryKey: ceQueryKeys.settings(),
    queryFn: () => api.settings(),
  });

  const libraryQuery = useQuery({
    queryKey: ceQueryKeys.library(),
    queryFn: () => api.library(),
  });

  const data = settingsQuery.data;

  useEffect(() => {
    if (!data) return;
    const o = data.office ?? emptyOfficeForm();
    setOfficeForm({
      name_ar: o.name_ar ?? '',
      name_fr: o.name_fr ?? '',
      addr_ar: o.addr_ar ?? '',
      addr_fr: o.addr_fr ?? '',
      wilaya: o.wilaya ?? '',
      baladia: o.baladia ?? '',
      tasjil_office: o.tasjil_office ?? '',
      tel: o.tel ?? '',
      fax: o.fax ?? '',
      mail: o.mail ?? '',
    });
    const fs = data.followup_settings;
    setStaleDays(String(fs?.stale_days ?? 7));
    setReminderDays(String(fs?.reminder_days ?? 3));
    setDefaultChannel(fs?.channel ?? 'هاتف');
    setSigningRule(data.signing_date_rule || 'last');
  }, [data]);

  useEffect(() => {
    if (!data) return;
    if (state.settingsAnchor !== 'library' && state.settingsAnchor !== 'docsPolicy') return;
    const targetId =
      state.settingsAnchor === 'library'
        ? '#settingsLibrarySection'
        : '#settingsDocsPolicySection';
    dispatch({ type: 'clearSettingsAnchor' });
    const anchorEl = rootRef.current?.querySelector(targetId);
    if (anchorEl && typeof anchorEl.scrollIntoView === 'function') {
      anchorEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [data, dispatch, state.settingsAnchor]);

  function notify(kind: 'ok' | 'error', message: string) {
    setFeedback({ kind, message });
  }

  const saveOfficeMutation = useMutation({
    mutationFn: (fields: CeOfficeIdentity) => api.saveOfficeIdentity(fields),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      notify('ok', 'تم حفظ هوية المكتب');
    },
    onError: (err) => {
      notify('error', getErrorMessage(err, 'تعذّر حفظ هوية المكتب'));
    },
  });

  const saveFollowupMutation = useMutation({
    mutationFn: (params: { stale_days: number; reminder_days: number; channel: string }) =>
      api.setFollowupSettings(params),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
      ]);
      notify('ok', 'تم حفظ سياسة المتابعة');
    },
    onError: (err) => {
      notify('error', getErrorMessage(err, 'تعذّر حفظ سياسة المتابعة'));
    },
  });

  const saveSigningRuleMutation = useMutation({
    mutationFn: (rule: string) => api.setSigningDateRule(rule),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
      ]);
      notify('ok', 'تم حفظ قاعدة تاريخ الإمضاء الافتراضية');
    },
    onError: (err) => {
      notify('error', getErrorMessage(err, 'تعذّر حفظ قاعدة تاريخ الإمضاء'));
    },
  });

  const healthMutation = useMutation({
    mutationFn: () => api.healthCheck(),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() });
      notify('ok', 'تم تحديث فحص الصحة وجرد البيانات الشخصية');
    },
    onError: (err) => {
      notify('error', getErrorMessage(err, 'تعذّر تشغيل فحص صحة النظام'));
    },
  });

  function handleOfficeSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveOfficeMutation.mutate(officeForm);
  }

  function handleFollowupSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveFollowupMutation.mutate({
      stale_days: Number(staleDays || 7),
      reminder_days: Number(reminderDays || 3),
      channel: defaultChannel.trim() || 'هاتف',
    });
  }

  function handleSigningRuleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveSigningRuleMutation.mutate(signingRule || 'last');
  }

  const signingRules = meta?.signing_rules ?? DEFAULT_SIGNING_RULES;

  return (
    <div className="ce-screen" ref={rootRef}>
      <div className="ce-screen-inner">
        <div className="ce-head">
          <div>
            <h1>الإعدادات والتدقيق</h1>
            <p>هوية المكتب الرسمية، ترخيص الجهاز، سياسة الوثائق والمتابعة، والأمن والتدقيق</p>
          </div>
        </div>

        {feedback ? (
          <div
            className={
              feedback.kind === 'error'
                ? 'notice warm matn-settings-feedback'
                : 'notice matn-dash-notice matn-settings-feedback'
            }
            role={feedback.kind === 'error' ? 'alert' : 'status'}
          >
            {feedback.message}
          </div>
        ) : null}

        {settingsQuery.isPending ? (
          <section className="ce-card" aria-busy="true">
            <p className="muted">جارٍ تحميل بيانات الإعدادات والتدقيق...</p>
          </section>
        ) : settingsQuery.isError ? (
          <section className="ce-card" role="alert">
            <div className="matn-reception-error">
              <div className="notice warm">
                {getErrorMessage(settingsQuery.error, 'تعذّر تحميل بيانات الإعدادات من المحرك')}
              </div>
              <button
                className="btn outline small"
                type="button"
                onClick={() => {
                  void settingsQuery.refetch();
                  void libraryQuery.refetch();
                }}
              >
                إعادة المحاولة
              </button>
            </div>
          </section>
        ) : data ? (
          <>
            {/* 1. هوية المكتب */}
            <section className="ce-card">
              <div className="ce-card-head">
                <h2>
                  <HouseIcon size={18} />
                  <span>هوية المكتب</span>
                </h2>
                <span className={data.identity?.complete ? 'ce-tag ok' : 'ce-tag warn'}>
                  {data.identity?.complete ? 'مكتملة' : 'ناقصة'}
                </span>
              </div>

              <form id="officeForm" onSubmit={handleOfficeSubmit}>
                <div className="ce-form-grid">
                  <label className="formlabel">
                    الاسم بالعربية *
                    <input
                      name="name_ar"
                      required
                      value={officeForm.name_ar}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, name_ar: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    الاسم بالفرنسية
                    <input
                      name="name_fr"
                      dir="ltr"
                      value={officeForm.name_fr}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, name_fr: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    العنوان بالعربية *
                    <input
                      name="addr_ar"
                      required
                      value={officeForm.addr_ar}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, addr_ar: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    العنوان بالفرنسية
                    <input
                      name="addr_fr"
                      dir="ltr"
                      value={officeForm.addr_fr}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, addr_fr: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    الولاية *
                    <input
                      name="wilaya"
                      required
                      value={officeForm.wilaya}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, wilaya: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    البلدية
                    <input
                      name="baladia"
                      value={officeForm.baladia}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, baladia: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    مكتب التسجيل
                    <input
                      name="tasjil_office"
                      value={officeForm.tasjil_office}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, tasjil_office: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    الهاتف
                    <input
                      name="tel"
                      dir="ltr"
                      value={officeForm.tel}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, tel: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    الفاكس
                    <input
                      name="fax"
                      dir="ltr"
                      value={officeForm.fax}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, fax: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    البريد الإلكتروني
                    <input
                      name="mail"
                      dir="ltr"
                      value={officeForm.mail}
                      onChange={(event) =>
                        setOfficeForm((prev) => ({ ...prev, mail: event.target.value }))
                      }
                      disabled={saveOfficeMutation.isPending}
                    />
                  </label>
                </div>

                <div className="matn-office-submit">
                  <button
                    className="btn primary"
                    type="submit"
                    disabled={saveOfficeMutation.isPending}
                  >
                    <SaveIcon size={15} />
                    <span>{saveOfficeMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ هوية المكتب'}</span>
                  </button>
                </div>
              </form>
            </section>

            {/* 2. ترخيص الجهاز (بدون اتصال) */}
            <LicenseSection
              license={data.license ?? { status: 'unlicensed', device_code: '' }}
              onNotify={notify}
            />

            {/* 3. سياسة الوثائق الإلزامية حسب نوع العقد */}
            <DocsPolicySection docsPolicies={data.docs_policies ?? []} onNotify={notify} />

            {/* 4 & 5. سياسة المتابعة وتواريخ الإمضاء + قفل الخمول والوصول المشفّر */}
            <div className="ce-grid-2 matn-settings-grid">
              <section className="ce-card">
                <div className="ce-card-head">
                  <h2>
                    <ClockIcon size={18} />
                    <span>سياسة متابعة النواقص وتواريخ الإمضاء</span>
                  </h2>
                </div>

                <form id="followupSetForm" onSubmit={handleFollowupSubmit}>
                  <label className="formlabel">
                    حدّ التأخر (أيام)
                    <input
                      type="number"
                      min={1}
                      max={365}
                      name="stale_days"
                      value={staleDays}
                      onChange={(event) => setStaleDays(event.target.value)}
                      disabled={saveFollowupMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    مهلة التذكير (أيام)
                    <input
                      type="number"
                      min={1}
                      max={365}
                      name="reminder_days"
                      value={reminderDays}
                      onChange={(event) => setReminderDays(event.target.value)}
                      disabled={saveFollowupMutation.isPending}
                    />
                  </label>
                  <label className="formlabel">
                    القناة الافتراضية
                    <input
                      name="channel"
                      value={defaultChannel}
                      onChange={(event) => setDefaultChannel(event.target.value)}
                      disabled={saveFollowupMutation.isPending}
                    />
                  </label>
                  <button
                    className="btn outline"
                    type="submit"
                    disabled={saveFollowupMutation.isPending}
                  >
                    حفظ سياسة المتابعة
                  </button>
                </form>

                <hr className="matn-modal-sep" />

                <form id="signingRuleDefaultForm" onSubmit={handleSigningRuleSubmit}>
                  <label className="formlabel">
                    قاعدة تاريخ الإمضاء الافتراضية للعقود متعددة التوقيع
                    <select
                      name="rule"
                      value={signingRule}
                      onChange={(event) => setSigningRule(event.target.value)}
                      disabled={saveSigningRuleMutation.isPending}
                    >
                      {signingRules.map((rule) => (
                        <option key={rule.key} value={rule.key}>
                          {rule.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="btn outline"
                    type="submit"
                    disabled={saveSigningRuleMutation.isPending}
                  >
                    حفظ قاعدة الإمضاء
                  </button>
                </form>
              </section>

              <SecuritySection
                encryption={data.encryption ?? {}}
                autoManaged={Boolean(data.auto_managed)}
                idleLockMinutes={data.idle_lock_minutes ?? 15}
                onNotify={notify}
                onOpenUnlock={() => setUnlockOpen(true)}
                onOpenRotate={() => setRotateOpen(true)}
              />
            </div>

            {/* 6 & 7. فحص صحة النظام وجرد البيانات الشخصية + النسخ الاحتياطي */}
            <div className="ce-grid-2 matn-settings-grid">
              <section className="ce-card">
                <div className="ce-card-head">
                  <h2>
                    <CheckCircleIcon size={18} />
                    <span>فحص صحة النظام وجرد البيانات الشخصية</span>
                  </h2>
                  <button
                    className="btn outline small"
                    type="button"
                    disabled={healthMutation.isPending}
                    onClick={() => healthMutation.mutate()}
                  >
                    {healthMutation.isPending ? 'جارٍ الفحص...' : 'إعادة الفحص'}
                  </button>
                </div>

                {(data.health?.checks ?? []).map((chk, idx) => (
                  <div className="ce-doc-row" key={`${chk.label}-${idx}`}>
                    <div>
                      <strong>{chk.label}</strong>
                      {chk.detail ? <div className="muted matn-library-note">{chk.detail}</div> : null}
                    </div>
                    <span className={chk.status === 'ok' ? 'ce-tag ok' : 'ce-tag bad'}>
                      {chk.status === 'ok' ? 'سليم' : 'تنبيه'}
                    </span>
                  </div>
                ))}

                <div className="ce-doc-row">
                  <span>جرد الأعمدة الشخصية (PII Inventory)</span>
                  <span
                    className={
                      data.pii_inventory?.plaintext_values ? 'ce-tag warn' : 'ce-tag ok'
                    }
                  >
                    {data.pii_inventory?.plaintext_values ?? 0} قيمة غير مشفّرة
                  </span>
                </div>

                <div className="ce-doc-row">
                  <span>حجم قاعدة البيانات</span>
                  <span className="mono">{fmtBytes(data.system?.db_bytes)}</span>
                </div>

                <div className="ce-doc-row">
                  <span>سلسلة التدقيق / الترقيم</span>
                  <span
                    className={
                      data.audit?.ok && data.numbering?.ok ? 'ce-tag ok' : 'ce-tag bad'
                    }
                  >
                    {data.audit?.ok ? '✓ تدقيق' : '✗ تدقيق'} ·{' '}
                    {data.numbering?.ok ? `✓ ترقيم (${data.numbering.chained ?? 0})` : '✗ ترقيم'}
                  </span>
                </div>
              </section>

              <section className="ce-card">
                <div className="ce-card-head">
                  <h2>
                    <SaveIcon size={18} />
                    <span>النسخ الاحتياطي وفحص الاستعادة</span>
                  </h2>
                </div>
                <p className="explain">
                  تُصدَّر لقطة SQLite متسقة مع كامل المرفقات وسجل التدقيق، ويمكنك اختبار صلاحية أي
                  نسخة احتياطية للاستعادة داخل مجلد معزول دون المساس بقاعدتك الحالية.
                </p>
                <div className="inline matn-backup-launch">
                  <button
                    className="btn primary small"
                    type="button"
                    onClick={() => setBackupOpen(true)}
                  >
                    مركز النسخ الاحتياطي والتدقيق
                  </button>
                </div>
              </section>
            </div>

            {/* 8. مكتبة القوالب وتخصيصها */}
            <LibrarySection
              libraryData={libraryQuery.data}
              isPending={libraryQuery.isPending}
              isError={libraryQuery.isError}
              error={libraryQuery.error}
              onRetry={() => void libraryQuery.refetch()}
              onNotify={notify}
              onOpenReport={(key, report) => setReportModal({ key, report })}
            />

            {/* 9. سجل التدقيق الأخير */}
            <section className="ce-card matn-settings-section">
              <div className="ce-card-head">
                <h2>
                  <ListIcon size={18} />
                  <span>سجل التدقيق الأخير</span>
                </h2>
              </div>

              <div className="ce-table-wrap">
                <table className="ce-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>الوقت</th>
                      <th>الفاعل</th>
                      <th>الإجراء</th>
                      <th>التفاصيل</th>
                      <th>المرجع</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data.audit_entries ?? []).slice(0, 25).length > 0 ? (
                      (data.audit_entries ?? []).slice(0, 25).map((entry) => (
                        <tr key={entry.id}>
                          <td className="mono">{entry.id}</td>
                          <td className="mono">{shortDate(entry.at)}</td>
                          <td>{entry.actor ?? '—'}</td>
                          <td>
                            <span className="mono">{entry.action ?? '—'}</span>
                          </td>
                          <td>{entry.detail ?? '—'}</td>
                          <td>
                            <span className="ce-tag">{entry.req_ref ?? '—'}</span>
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={6} className="muted">
                          لا توجد قيود في سجل التدقيق بعد.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        ) : null}
      </div>

      <BackupDialog
        open={backupOpen}
        selectedDepotId={state.selectedDepotId}
        onClose={() => setBackupOpen(false)}
      />

      <UnlockVaultDialog
        open={unlockOpen}
        onClose={() => setUnlockOpen(false)}
        onSuccess={(message) => notify('ok', message)}
      />

      <RotatePassphraseDialog
        open={rotateOpen}
        onClose={() => setRotateOpen(false)}
        onSuccess={(message) => notify('ok', message)}
      />

      <TemplateReportDialog
        open={reportModal !== null}
        templateKey={reportModal?.key ?? ''}
        report={reportModal?.report ?? null}
        onClose={() => setReportModal(null)}
      />
    </div>
  );
}
