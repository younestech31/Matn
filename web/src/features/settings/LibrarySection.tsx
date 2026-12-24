import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeLibraryResponse, CeLibraryRow } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { ConfirmDeleteDialog } from '../../components/dialogs/ConfirmDeleteDialog';
import {
  CheckCircleIcon,
  DocIcon,
  DownloadIcon,
  ListIcon,
  UndoIcon,
  UploadIcon,
} from '../../components/Icons';
import { shortDate } from '../../lib/format';
import { useAppState } from '../../state/appState';

interface LibrarySectionProps {
  libraryData?: CeLibraryResponse;
  isPending: boolean;
  isError: boolean;
  error: unknown;
  onRetry: () => void;
  onNotify: (kind: 'ok' | 'error', message: string) => void;
  onOpenReport: (key: string, report: Record<string, unknown>) => void;
}

function getUsageBadge(row: CeLibraryRow): { cls: string; label: string } {
  if (row.office_state === 'active') return { cls: 'ok', label: 'قالب المكتب' };
  if (row.office_state === 'damaged') {
    return { cls: 'bad', label: 'قالب المكتب تالف — يُستخدم الافتراضي' };
  }
  if (row.default_available) return { cls: '', label: 'القالب الافتراضي' };
  return { cls: 'bad', label: 'القالب الافتراضي غير متاح' };
}

export function LibrarySection({
  libraryData,
  isPending,
  isError,
  error,
  onRetry,
  onNotify,
  onOpenReport,
}: LibrarySectionProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { dispatch } = useAppState();
  const [restoreTarget, setRestoreTarget] = useState<CeLibraryRow | null>(null);

  const parity = libraryData?.parity ?? {};
  const libRows = libraryData?.rows ?? [];

  async function invalidateLibraryQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.library() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
    ]);
  }

  const installMutation = useMutation({
    mutationFn: () => api.installLibrary(),
    onSuccess: async () => {
      await invalidateLibraryQueries();
      onNotify('ok', 'تم التحقق من القوالب وإعادة تثبيتها');
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر إعادة تثبيت القوالب'));
    },
  });

  const downloadDefaultMutation = useMutation({
    mutationFn: async (row: CeLibraryRow) => {
      const dest = await api.adapter.pickSaveFile({
        suggestedName: `${row.label} - الأصلي.docx`,
        filter: 'مستند Word (*.docx)',
      });
      if (dest === null) return { cancelled: true as const };
      const res = await api.downloadDefaultTemplate(row.key, dest || '');
      if (res.staged_rel) {
        await api.adapter.triggerStagedDownload(res.staged_rel);
      }
      return { cancelled: false as const };
    },
    onSuccess: (res) => {
      if (!res.cancelled) {
        onNotify('ok', 'تم تنزيل القالب الافتراضي');
      }
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تنزيل القالب الافتراضي'));
    },
  });

  const downloadOfficeMutation = useMutation({
    mutationFn: async (row: CeLibraryRow) => {
      const dest = await api.adapter.pickSaveFile({
        suggestedName: `${row.label} - قالب المكتب.docx`,
        filter: 'مستند Word (*.docx)',
      });
      if (dest === null) return { cancelled: true as const };
      const res = await api.downloadOfficeTemplate(row.key, dest || '');
      if (res.staged_rel) {
        await api.adapter.triggerStagedDownload(res.staged_rel);
      }
      return { cancelled: false as const };
    },
    onSuccess: (res) => {
      if (!res.cancelled) {
        onNotify('ok', 'تم تنزيل قالب المكتب');
      }
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تنزيل قالب المكتب'));
    },
  });

  const importOfficeMutation = useMutation({
    mutationFn: async (row: CeLibraryRow) => {
      const picked = await api.adapter.pickOpenFile({
        caption: 'اختر القالب المعدّل',
        accept: '.docx',
        filter: 'مستند Word (*.docx)',
      });
      if (!picked) return null;
      const res = await api.importOfficeTemplate(row.key, picked.source_path);
      return { row, res };
    },
    onSuccess: async (payload) => {
      if (!payload) return;
      await invalidateLibraryQueries();
      const warnings = payload.res.warnings;
      const warnSuffix = warnings && warnings.length > 0 ? ` (${warnings.join('؛ ')})` : '';
      onNotify('ok', `تم تفعيل قالب المكتب لـ«${payload.row.label}»${warnSuffix}`);
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر استيراد قالب المكتب'));
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (row: CeLibraryRow) => api.restoreDefaultTemplate(row.key),
    onSuccess: async () => {
      setRestoreTarget(null);
      await invalidateLibraryQueries();
      onNotify('ok', 'تمت استعادة القالب الافتراضي');
    },
    onError: (err) => {
      setRestoreTarget(null);
      onNotify('error', getErrorMessage(err, 'تعذّر استعادة القالب الافتراضي'));
    },
  });

  const reportMutation = useMutation({
    mutationFn: async (key: string) => ({
      key,
      report: await api.templateReport(key),
    }),
    onSuccess: ({ key, report }) => {
      onOpenReport(key, report);
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر جلب تقرير القالب'));
    },
  });

  const busy =
    installMutation.isPending ||
    downloadDefaultMutation.isPending ||
    downloadOfficeMutation.isPending ||
    importOfficeMutation.isPending ||
    restoreMutation.isPending ||
    reportMutation.isPending;

  return (
    <section className="ce-card matn-settings-section" id="settingsLibrarySection">
      <div className="ce-card-head">
        <h2>
          <DocIcon size={18} />
          <span>مكتبة القوالب وتخصيصها</span>
        </h2>
        <div className="inline" style={{ gap: 8, flexWrap: 'wrap' }}>
          <button
            className="btn outline small"
            type="button"
            onClick={() => dispatch({ type: 'navigate', screen: 'models' })}
          >
            <ListIcon size={15} />
            <span>إدارة نماذج العقود</span>
          </button>
          <button
            className="btn primary small"
            type="button"
            disabled={busy}
            onClick={() => installMutation.mutate()}
          >
            <CheckCircleIcon size={15} />
            <span>إعادة تثبيت وتحقق</span>
          </button>
        </div>
      </div>

      {parity.reconciliation ? (
        <p className="muted matn-library-reconcile">{parity.reconciliation}</p>
      ) : null}

      <div className="notice matn-library-explain">
        <strong>كيف تعمل المكتبة:</strong> لكل نوع وثيقة <strong>قالب افتراضي</strong> يأتي مع
        البرنامج ولا يُعدَّل. يمكن لمكتبك أن يضيف <strong>قالب مكتب</strong> واحدًا: نزّل الأصل،
        عدّله في Word، ثم استورده، فيُستخدم مباشرة في الوثائق الجديدة. يتحقق البرنامج من الملف قبل
        تفعيله، وإن فشل الفحص يبقى القالب السابق كما هو. ويمكنك في أي وقت{' '}
        <strong>استعادة الافتراضي</strong> لنوع بعينه.
      </div>

      {isPending ? (
        <div className="muted">جارٍ تحميل مكتبة القوالب الرسمية...</div>
      ) : isError ? (
        <div className="matn-reception-error" role="alert">
          <div className="notice warm">
            {getErrorMessage(error, 'تعذّر تحميل مكتبة القوالب الرسمية')}
          </div>
          <button className="btn outline small" type="button" onClick={onRetry}>
            إعادة المحاولة
          </button>
        </div>
      ) : (
        <>
          <div className="ce-kpis matn-library-kpis">
            <div className="ce-kpi">
              <span>الأنواع المعروضة</span>
              <strong>{parity.observed_rows ?? 0}</strong>
            </div>
            <div className="ce-kpi ok">
              <span>قوالب افتراضية متاحة</span>
              <strong>{libRows.filter((row) => row.default_available).length}</strong>
            </div>
            <div className="ce-kpi">
              <span>مخصّصة للمكتب</span>
              <strong>{libRows.filter((row) => row.office_state === 'active').length}</strong>
            </div>
            <div className="ce-kpi warn">
              <span>تالفة (تُستخدم الافتراضي)</span>
              <strong>{libRows.filter((row) => row.office_state === 'damaged').length}</strong>
            </div>
          </div>

          <div className="ce-table-wrap">
            <table className="ce-table">
              <thead>
                <tr>
                  <th>المجموعة</th>
                  <th>نوع الوثيقة</th>
                  <th>الاستخدام الحالي</th>
                  <th>الإجراءات</th>
                </tr>
              </thead>
              <tbody>
                {libRows.map((row) => {
                  if (!row.default_available && row.office_state === undefined) {
                    return (
                      <tr key={row.key}>
                        <td className="muted">{row.group}</td>
                        <td>
                          <strong>{row.label}</strong>
                          {row.note ? <div className="muted matn-library-note">{row.note}</div> : null}
                        </td>
                        <td>
                          <span className="ce-tag">لا قالب رسمي</span>
                        </td>
                        <td>—</td>
                      </tr>
                    );
                  }

                  const usage = getUsageBadge(row);

                  return (
                    <tr key={row.key}>
                      <td className="muted">{row.group}</td>
                      <td>
                        <strong>{row.label}</strong>
                        {row.note ? <div className="muted matn-library-note">{row.note}</div> : null}
                      </td>
                      <td>
                        <span className={`ce-tag ${usage.cls}`.trim()}>{usage.label}</span>
                        {row.office_imported_at ? (
                          <div className="muted matn-library-note">
                            استيراد: {shortDate(row.office_imported_at)}
                          </div>
                        ) : null}
                      </td>
                      <td>
                        <div className="inline matn-library-row-actions">
                          {row.default_available ? (
                            <button
                              className="btn outline small"
                              type="button"
                              disabled={busy}
                              onClick={() => downloadDefaultMutation.mutate(row)}
                            >
                              <DownloadIcon size={14} />
                              <span>تنزيل الافتراضي</span>
                            </button>
                          ) : null}
                          {row.office_state === 'active' ? (
                            <button
                              className="btn outline small"
                              type="button"
                              disabled={busy}
                              onClick={() => downloadOfficeMutation.mutate(row)}
                            >
                              <DownloadIcon size={14} />
                              <span>تنزيل قالب المكتب</span>
                            </button>
                          ) : null}
                          {row.default_available ? (
                            <button
                              className="btn primary small"
                              type="button"
                              disabled={busy}
                              onClick={() => importOfficeMutation.mutate(row)}
                            >
                              <UploadIcon size={14} />
                              <span>استيراد قالب معدّل</span>
                            </button>
                          ) : null}
                          {row.office_state === 'active' || row.office_state === 'damaged' ? (
                            <button
                              className="btn outline small"
                              type="button"
                              disabled={busy}
                              onClick={() => setRestoreTarget(row)}
                            >
                              <UndoIcon size={14} />
                              <span>استعادة الافتراضي</span>
                            </button>
                          ) : null}
                          {row.status === 'INSTALLED' ? (
                            <button
                              className="btn outline small"
                              type="button"
                              disabled={busy}
                              onClick={() => reportMutation.mutate(row.key)}
                            >
                              فحص
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}

      <ConfirmDeleteDialog
        open={restoreTarget !== null}
        title="استعادة القالب الافتراضي"
        message={
          restoreTarget
            ? `استعادة القالب الافتراضي لـ«${restoreTarget.label}»؟ سيُزال تخصيص هذا النوع فقط.`
            : ''
        }
        confirmLabel="استعادة الافتراضي"
        busyLabel="جارٍ التنفيذ..."
        tone="primary"
        busy={restoreMutation.isPending}
        onCancel={() => setRestoreTarget(null)}
        onConfirm={() => {
          if (restoreTarget) {
            restoreMutation.mutate(restoreTarget);
          }
        }}
      />
    </section>
  );
}
