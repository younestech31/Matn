import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeCreateDepotResult, CeMetaResponse } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { NewDepotDialog } from '../../components/dialogs/NewDepotDialog';
import {
  CheckCircleIcon,
  ClockIcon,
  DateIcon,
  DocIcon,
  HouseIcon,
  ListCheckIcon,
  PenIcon,
  PlusIcon,
  ScalesIcon,
} from '../../components/Icons';
import { useAppState } from '../../state/appState';
import { stateTagClass } from './stateTag';

const DASHBOARD_WORK_QUEUE_LIMIT = 15;
const COMPLIANCE_DISPLAY_LIMIT = 6;

interface DashboardProps {
  meta?: CeMetaResponse;
}

export function Dashboard({ meta }: DashboardProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { dispatch } = useAppState();
  const [newDepotOpen, setNewDepotOpen] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; message: string } | null>(null);

  const dashboardQuery = useQuery({
    queryKey: ceQueryKeys.dashboard(DASHBOARD_WORK_QUEUE_LIMIT),
    queryFn: () => api.dashboard(DASHBOARD_WORK_QUEUE_LIMIT),
  });

  const loadDemoMutation = useMutation({
    mutationFn: () => api.loadDemoData(),
    onSuccess: async () => {
      setFeedback({ kind: 'ok', message: 'تم تحميل ملف تجريبي للمعاينة' });
      dispatch({ type: 'notify', message: 'تم تحميل ملف تجريبي للمعاينة' });
      await queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() });
    },
    onError: (err) => {
      setFeedback({
        kind: 'error',
        message: getErrorMessage(err, 'تعذّر تحميل البيانات التجريبية'),
      });
    },
  });

  function handleOpenDepot(depotId: number) {
    dispatch({ type: 'navigate', screen: 'editor', depotId });
  }

  function handleCreatedDepot(result: CeCreateDepotResult) {
    const refNo = result.view?.depot?.ref_no ?? result.depot_id;
    dispatch({ type: 'notify', message: `تم إنشاء الملف #${refNo}` });
    dispatch({ type: 'navigate', screen: 'editor', depotId: result.depot_id });
  }

  if (dashboardQuery.isPending) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <div className="ce-card" aria-busy="true">
            <p className="muted">جارٍ تحميل بيانات لوحة القيادة...</p>
          </div>
        </div>
      </div>
    );
  }

  if (dashboardQuery.isError) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <div className="ce-card" role="alert">
            <div className="notice warm">
              {getErrorMessage(dashboardQuery.error, 'تعذّر تحميل لوحة القيادة')}
            </div>
            <div style={{ marginTop: 12 }}>
              <button
                className="btn outline small"
                type="button"
                onClick={() => void dashboardQuery.refetch()}
                disabled={dashboardQuery.isFetching}
              >
                <ClockIcon size={15} />
                <span>إعادة المحاولة</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const data = dashboardQuery.data;
  const depots = data.depots ?? [];
  const workQueue = data.work_queue ?? { items: [], total: 0, counts: {} };
  const workCounts = workQueue.counts ?? {};
  const approvalQueue = data.approval_queue ?? { rows: [], count: 0, ready: 0 };
  const draftsReady = data.drafts_ready ?? [];
  const reception = data.reception ?? { total: 0, with_missing: 0, stale: 0 };
  const parity = data.parity ?? {};
  const compliance = data.compliance ?? {};
  const complianceItems = compliance.items ?? [];
  const complianceAtRisk = compliance.at_risk ?? [];
  const auditOk = Boolean(data.audit?.ok);
  const numberingOk = Boolean(data.numbering?.ok);
  const officeName = data.identity?.name_ar || 'مكتب التوثيق';
  const officeWilaya = data.identity?.wilaya || '';
  const modelesCount =
    data.modeles_count != null ? data.modeles_count : (meta?.modeles?.length ?? 0);
  const isRefreshing = dashboardQuery.isFetching;

  return (
    <div className="ce-screen">
      <div className="ce-screen-inner">
        <div className="ce-head">
          <div>
            <h1>لوحة القيادة</h1>
            <p>
              {officeName}
              {officeWilaya ? ` — ${officeWilaya}` : ''} · متابعة الملفات والاعتمادات والسجل
            </p>
          </div>
          <div className="ce-actions">
            <button
              className="btn outline"
              type="button"
              onClick={() => {
                setFeedback(null);
                void dashboardQuery.refetch();
              }}
              disabled={isRefreshing}
            >
              <ClockIcon size={15} />
              <span>{isRefreshing ? 'جارٍ التحديث...' : 'تحديث'}</span>
            </button>
            <button
              className="btn primary"
              type="button"
              onClick={() => setNewDepotOpen(true)}
            >
              <PlusIcon size={15} />
              <span>استقبال ملف جديد</span>
            </button>
          </div>
        </div>

        {feedback ? (
          <div
            className={feedback.kind === 'error' ? 'notice warm' : 'notice matn-dash-notice'}
            role={feedback.kind === 'error' ? 'alert' : 'status'}
            style={{ marginBottom: 14 }}
          >
            {feedback.message}
          </div>
        ) : null}

        <div className="ce-kpis" aria-label="مؤشرات لوحة القيادة">
          <div className={`ce-kpi ${workQueue.total ? 'warn' : 'ok'}`}>
            <span>مهام اليوم</span>
            <strong>{workQueue.total}</strong>
            <small>
              {workCounts.missing ?? 0} نواقص · {workCounts.approve ?? 0} للاعتماد ·{' '}
              {workCounts.index ?? 0} للفهرسة
            </small>
          </div>
          <div className={`ce-kpi ${approvalQueue.count ? 'warn' : ''}`}>
            <span>طابور الاعتماد</span>
            <strong>{approvalQueue.count}</strong>
            <small>{approvalQueue.ready ?? 0} جاهز للاعتماد</small>
          </div>
          <div className="ce-kpi">
            <span>ملفات الاستقبال النشطة</span>
            <strong>{reception.total}</strong>
            <small>
              {reception.with_missing} بنواقص · {reception.stale} متأخرة
            </small>
          </div>
          <div className="ce-kpi">
            <span>نماذج العقود</span>
            <strong>{modelesCount}</strong>
            <small>بنود وصياغات قابلة للحفظ</small>
          </div>
          <div className={`ce-kpi ${parity.all_identical ? 'ok' : 'warn'}`}>
            <span>قوالب Word الرسمية</span>
            <strong>
              {parity.installed ?? 0} / {parity.official_files ?? 0}
            </strong>
            <small>
              {parity.all_identical ? 'ثابتة ومطابقة (SHA-256)' : 'تحتاج تثبيت أو تحقق'}
            </small>
          </div>
          <div className={`ce-kpi ${auditOk && numberingOk ? 'ok' : 'warn'}`}>
            <span>سلامة السلاسل</span>
            <strong>{auditOk && numberingOk ? 'سليمة' : 'تنبيه'}</strong>
            <small>
              التدقيق: {auditOk ? '✓' : '✗'} · الترقيم: {numberingOk ? '✓' : '✗'}
            </small>
          </div>
        </div>

        {depots.length === 0 ? (
          <section className="ce-card matn-dash-empty-card" aria-label="بداية المكتب النظيفة">
            <div className="ce-card-head">
              <h2>
                <HouseIcon size={18} />
                <span>بداية المكتب النظيفة</span>
              </h2>
              <span className="ce-tag ok">قاعدة حقيقية فارغة</span>
            </div>
            <p className="explain">
              تبدأ قاعدة البيانات دون ملفات تجريبية مفروضة. أدخل هوية المكتب ثم سجّل أول ملف إيداع
              فعلي، أو حمّل مثالًا تجريبيًا للمعاينة فقط إذا رغبت.
            </p>
            <div className="matn-dash-empty-actions">
              <button
                className="btn primary small"
                type="button"
                onClick={() => dispatch({ type: 'navigate', screen: 'settings' })}
              >
                <HouseIcon size={15} />
                <span>إعداد هوية المكتب</span>
              </button>
              <button
                className="btn outline small"
                type="button"
                onClick={() => setNewDepotOpen(true)}
              >
                <PlusIcon size={15} />
                <span>تسجيل أول ملف</span>
              </button>
              <button
                className="btn ghost small"
                type="button"
                disabled={loadDemoMutation.isPending}
                onClick={() => {
                  setFeedback(null);
                  loadDemoMutation.mutate();
                }}
              >
                <DocIcon size={15} />
                <span>
                  {loadDemoMutation.isPending
                    ? 'جارٍ التحميل...'
                    : 'تحميل بيانات تجريبية للمعاينة'}
                </span>
              </button>
            </div>
          </section>
        ) : null}

        <div className="ce-grid-2">
          <section className="ce-card" aria-label="قائمة العمل اليومية">
            <div className="ce-card-head">
              <h2>
                <ListCheckIcon size={18} />
                <span>قائمة العمل اليومية</span>
              </h2>
              <button
                className="btn outline small"
                type="button"
                onClick={() => dispatch({ type: 'navigate', screen: 'reception' })}
              >
                كل الملفات
              </button>
            </div>
            {workQueue.items.length > 0 ? (
              <div className="ce-table-wrap">
                <table className="ce-table">
                  <thead>
                    <tr>
                      <th>المرجع</th>
                      <th>الأطراف</th>
                      <th>المطلوب</th>
                      <th>الحالة</th>
                      <th className="matn-dash-actions-col">إجراء</th>
                    </tr>
                  </thead>
                  <tbody>
                    {workQueue.items.map((item) => (
                      <tr key={`${item.depot_id}-${item.kind ?? item.action}`}>
                        <td>
                          <span className="mono">#{item.ref_no}</span>
                        </td>
                        <td>
                          <strong>{item.party1 || '—'}</strong>
                          {item.party2 ? (
                            <span className="muted matn-dash-party2">× {item.party2}</span>
                          ) : null}
                        </td>
                        <td>
                          <div>{item.action}</div>
                          <small className="muted">{item.reason}</small>
                        </td>
                        <td>
                          <span className={`ce-tag ${stateTagClass(item.state)}`}>
                            {item.state_label}
                          </span>
                        </td>
                        <td>
                          <button
                            className="btn ghost small"
                            type="button"
                            onClick={() => handleOpenDepot(item.depot_id)}
                          >
                            فتح
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="ce-empty">لا توجد مهام معلقة حاليًا.</div>
            )}
          </section>

          <div className="matn-dash-side">
            <section className="ce-card" aria-label="مسوّدات بانتظار الاعتماد">
              <div className="ce-card-head">
                <h2>
                  <CheckCircleIcon size={18} />
                  <span>مسوّدات بانتظار الاعتماد</span>
                </h2>
              </div>
              {approvalQueue.rows.length > 0 ? (
                approvalQueue.rows.map((row) => {
                  const wcUpToDate =
                    row.working_copy?.up_to_date ?? row.working_copy_up_to_date ?? false;
                  const blocking = row.blocking ?? [];
                  return (
                    <div className="ce-doc-row" key={row.depot_id}>
                      <div>
                        <strong>
                          #{row.ref_no} — {row.party1 || '—'}
                        </strong>
                        <div className="muted">
                          {row.type_label || '—'} · الإصدار {row.revision ?? 1}
                          {wcUpToDate ? ' · نسخة العمل مطابقة' : ''}
                        </div>
                        {blocking.length > 0 ? (
                          <div className="inline-hint">{blocking[0]}</div>
                        ) : null}
                      </div>
                      <button
                        className={`btn ${row.approvable ? 'primary' : 'outline'} small`}
                        type="button"
                        onClick={() => handleOpenDepot(row.depot_id)}
                      >
                        {row.approvable ? 'جاهز للاعتماد' : 'فتح المسوّدة'}
                      </button>
                    </div>
                  );
                })
              ) : (
                <div className="muted">لا توجد مسوّدات غير معتمدة حاليًا.</div>
              )}
            </section>

            <section className="ce-card" aria-label="مسوّدات مكتملة وجاهزة">
              <div className="ce-card-head">
                <h2>
                  <PenIcon size={18} />
                  <span>مسوّدات مكتملة وجاهزة لنسخة العمل / الاعتماد</span>
                </h2>
                <span className={`ce-tag ${draftsReady.length ? 'ok' : ''}`}>
                  {draftsReady.length}
                </span>
              </div>
              {draftsReady.length > 0 ? (
                draftsReady.map((draft) => (
                  <div className="ce-doc-row" key={draft.depot_id}>
                    <div>
                      <strong>
                        #{draft.ref_no ?? draft.depot_id} — {draft.party1 || ''}
                      </strong>
                      <div className="muted">{draft.headline || 'جميع الحقول مكتملة'}</div>
                    </div>
                    <button
                      className="btn outline small"
                      type="button"
                      onClick={() => handleOpenDepot(draft.depot_id)}
                    >
                      فتح للعمل
                    </button>
                  </div>
                ))
              ) : (
                <div className="muted">لا توجد مسوّدات مكتملة جاهزة حاليًا.</div>
              )}
            </section>

            <section className="ce-card" aria-label="مؤشرات الالتزام بالآجال">
              <div className="ce-card-head">
                <h2>
                  <DateIcon size={18} />
                  <span>مؤشرات الالتزام بالآجال</span>
                </h2>
                <span className={`ce-tag ${complianceAtRisk.length ? 'bad' : 'ok'}`}>
                  {complianceAtRisk.length ? `${complianceAtRisk.length} في خطر` : 'ملتزمة'}
                </span>
              </div>
              {complianceItems.length > 0 ? (
                complianceItems.slice(0, COMPLIANCE_DISPLAY_LIMIT).map((item) => {
                  const done = Boolean(item.registered && item.published);
                  const tagClass = item.at_risk ? 'bad' : done ? 'ok' : 'warn';
                  const tagText = item.at_risk
                    ? 'متجاوز للأجل'
                    : done
                      ? 'منجَز'
                      : 'ضمن المهلة';
                  return (
                    <div className="ce-doc-row" key={item.acte_id}>
                      <div>
                        <strong>فهرس: {item.repertoire || item.acte_id}</strong>
                        <div className="muted">
                          مرّ {item.days_elapsed ?? 0} يومًا · الحدّ {compliance.window_days ?? 30}{' '}
                          يومًا
                        </div>
                      </div>
                      <span className={`ce-tag ${tagClass}`}>{tagText}</span>
                    </div>
                  );
                })
              ) : (
                <div className="muted">لا توجد عقود مفهرسة ضمن متابعة الآجال بعد.</div>
              )}
            </section>

            <section className="ce-card" aria-label="حالة المطابقة والأمان">
              <div className="ce-card-head">
                <h2>
                  <ScalesIcon size={18} />
                  <span>حالة المطابقة والأمان</span>
                </h2>
              </div>
              <div className="ce-doc-row">
                <span>سلسلة التدقيق (Audit Chain)</span>
                <span className={`ce-tag ${auditOk ? 'ok' : 'bad'}`}>
                  {auditOk ? 'متصلة وسليمة' : 'تلف'}
                </span>
              </div>
              <div className="ce-doc-row">
                <span>سلسلة الترقيم (Numbering Chain)</span>
                <span className={`ce-tag ${numberingOk ? 'ok' : 'bad'}`}>
                  {numberingOk ? 'متسلسلة وسليمة' : 'ثغرة أو خلل'}
                </span>
              </div>
              <div className="ce-doc-row">
                <span>حالة القوالب المرجعية الرسمية</span>
                <span className={`ce-tag ${parity.all_identical ? 'ok' : 'warn'}`}>
                  {parity.observed_rows ?? 0} نوعًا ({parity.installed ?? 0} مثبّت)
                </span>
              </div>
            </section>
          </div>
        </div>
      </div>

      <NewDepotDialog
        open={newDepotOpen}
        actTypes={meta?.act_types ?? []}
        onClose={() => setNewDepotOpen(false)}
        onGoToSettings={() => dispatch({ type: 'navigate', screen: 'settings' })}
        onCreated={handleCreatedDepot}
      />
    </div>
  );
}
