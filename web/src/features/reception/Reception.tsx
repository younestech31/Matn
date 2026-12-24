import { useState, type KeyboardEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeCreateDepotResult, CeMetaResponse } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { FollowupDialog } from '../../components/dialogs/FollowupDialog';
import { NewDepotDialog } from '../../components/dialogs/NewDepotDialog';
import { ClockIcon, PlusIcon, SearchIcon } from '../../components/Icons';
import { fmtMoney, shortDate } from '../../lib/format';
import { useAppState, type ReceptionFilterState } from '../../state/appState';
import { stateTagClass } from '../dashboard/stateTag';

const RECEPTION_LIMIT = 200;

interface ReceptionProps {
  meta?: CeMetaResponse;
}

function docsTagClass(status?: string): '' | 'ok' | 'gold' {
  if (status === 'user_confirmed') return 'ok';
  if (status === 'has_attachments') return 'gold';
  return '';
}

/**
 * Reception screen migrated from web/js/views/reception.js.
 * Filter values persist in appState across navigation; search, filtering,
 * docs completeness labels, and follow-up persistence stay strictly in Python.
 */
export function Reception({ meta }: ReceptionProps) {
  const api = useCeApi();
  const { state, dispatch } = useAppState();
  const applied = state.receptionFilter;

  const [queryInput, setQueryInput] = useState(applied.query);
  const [newDepotOpen, setNewDepotOpen] = useState(false);
  const [followupDepotId, setFollowupDepotId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; message: string } | null>(null);

  const searchQuery = useQuery({
    queryKey: ceQueryKeys.depots(applied.query, applied.state, applied.onlyMissing, RECEPTION_LIMIT),
    queryFn: () =>
      api.searchDepots({
        query: applied.query,
        state: applied.state,
        only_missing: applied.onlyMissing,
        limit: RECEPTION_LIMIT,
      }),
  });

  function applyFilters(next?: Partial<ReceptionFilterState>) {
    setFeedback(null);
    dispatch({
      type: 'setReceptionFilter',
      filter: {
        query: next?.query !== undefined ? next.query : queryInput.trim(),
        state: next?.state !== undefined ? next.state : applied.state,
        onlyMissing: next?.onlyMissing !== undefined ? next.onlyMissing : applied.onlyMissing,
      },
    });
  }

  function handleSearchKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      applyFilters();
    }
  }

  function handleOpenDepot(depotId: number) {
    dispatch({ type: 'navigate', screen: 'editor', depotId });
  }

  function handleCreatedDepot(result: CeCreateDepotResult) {
    const refNo = result.view?.depot?.ref_no ?? result.depot_id;
    dispatch({ type: 'notify', message: `تم إنشاء الملف #${refNo}` });
    dispatch({ type: 'navigate', screen: 'editor', depotId: result.depot_id });
  }

  function handleFollowupSaved() {
    setFeedback({ kind: 'ok', message: 'تم تسجيل المتابعة' });
    dispatch({ type: 'notify', message: 'تم تسجيل المتابعة' });
  }

  const rows = searchQuery.data?.rows ?? [];
  const overview = searchQuery.data?.overview;
  const states = meta?.states ?? [];

  return (
    <div className="ce-screen">
      <div className="ce-screen-inner">
        <div className="ce-head">
          <div>
            <h1>الاستقبال والمتابعة</h1>
            <p>تسجيل الإيداعات، مراقبة النواقص، إرفاق الوثائق الأصلية، وسجل المتابعة اليومية</p>
          </div>
          <div className="ce-actions">
            <button
              className="btn outline"
              type="button"
              onClick={() => {
                setFeedback(null);
                void searchQuery.refetch();
              }}
              disabled={searchQuery.isFetching}
            >
              <ClockIcon size={15} />
              <span>{searchQuery.isFetching ? 'جارٍ التحديث...' : 'تحديث'}</span>
            </button>
            <button
              className="btn primary"
              type="button"
              onClick={() => setNewDepotOpen(true)}
            >
              <PlusIcon size={15} />
              <span>إيداع جديد</span>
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

        <section className="ce-card" aria-label="قائمة ملفات الاستقبال">
          <div className="ce-filters">
            <input
              type="search"
              aria-label="بحث في الملفات"
              placeholder="بحث برقم المرجع، الطرف الأول، الطرف الثاني، الفهرس…"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              onKeyDown={handleSearchKeyDown}
            />
            <select
              aria-label="تصفية حسب المرحلة"
              value={applied.state}
              onChange={(e) => applyFilters({ state: e.target.value })}
            >
              <option value="">كل المراحل</option>
              {states.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </select>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={applied.onlyMissing}
                onChange={(e) => applyFilters({ onlyMissing: e.target.checked })}
              />
              <span>بنواقص فقط ({overview?.with_missing ?? 0})</span>
            </label>
            <button
              className="btn outline small"
              type="button"
              onClick={() => applyFilters()}
              disabled={searchQuery.isFetching}
            >
              <SearchIcon size={15} />
              <span>بحث</span>
            </button>
          </div>

          {searchQuery.isPending ? (
            <div className="ce-empty" aria-busy="true">
              جارٍ تحميل ملفات الاستقبال...
            </div>
          ) : searchQuery.isError ? (
            <div className="matn-reception-error" role="alert">
              <div className="notice warm">
                {getErrorMessage(searchQuery.error, 'تعذّر تحميل ملفات الاستقبال')}
              </div>
              <button
                className="btn outline small"
                type="button"
                onClick={() => void searchQuery.refetch()}
                disabled={searchQuery.isFetching}
              >
                <ClockIcon size={15} />
                <span>إعادة المحاولة</span>
              </button>
            </div>
          ) : rows.length > 0 ? (
            <div className="ce-table-wrap">
              <table className="ce-table matn-reception-table">
                <thead>
                  <tr>
                    <th>المرجع</th>
                    <th>الأطراف</th>
                    <th>نوع العقد</th>
                    <th>القيمة المصرحة</th>
                    <th>تاريخ الاستقبال</th>
                    <th>الوثائق (اختياري)</th>
                    <th>المرحلة</th>
                    <th className="matn-dash-actions-col matn-reception-sticky-col">إجراء</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => {
                    const dc = row.docs_completeness;
                    const dcClass = docsTagClass(dc?.status);
                    const dcLabel =
                      dc?.label || (row.missing_count ? 'لا توجد وثائق مرفقة' : 'توجد وثائق مرفقة');
                    return (
                      <tr key={row.id}>
                        <td>
                          <span className="mono">
                            #{row.ref_no}
                            {row.year != null ? `/${row.year}` : ''}
                          </span>
                          {row.acte?.repertoire ? (
                            <div className="muted matn-reception-sub">
                              فهرس: {row.acte.repertoire}
                            </div>
                          ) : null}
                        </td>
                        <td>
                          <strong>{row.party1 || '—'}</strong>
                          {row.party2 ? (
                            <span className="muted matn-dash-party2">{row.party2}</span>
                          ) : null}
                        </td>
                        <td>{row.type_label || '—'}</td>
                        <td className="num">{fmtMoney(row.declared_value)}</td>
                        <td className="num">{shortDate(row.received_at)}</td>
                        <td>
                          <span className={`ce-tag ${dcClass}`}>{dcLabel}</span>
                        </td>
                        <td>
                          <span className={`ce-tag ${stateTagClass(row.state)}`}>
                            {row.state_label}
                          </span>
                        </td>
                        <td className="matn-reception-sticky-col">
                          <div className="inline matn-reception-actions">
                            <button
                              className="btn outline small"
                              type="button"
                              onClick={() => setFollowupDepotId(row.id)}
                            >
                              متابعة
                            </button>
                            <button
                              className="btn primary small"
                              type="button"
                              onClick={() => handleOpenDepot(row.id)}
                            >
                              فتح
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="ce-empty">لا توجد ملفات مطابقة للبحث الحالي.</div>
          )}
        </section>
      </div>

      <NewDepotDialog
        open={newDepotOpen}
        actTypes={meta?.act_types ?? []}
        onClose={() => setNewDepotOpen(false)}
        onGoToSettings={() => dispatch({ type: 'navigate', screen: 'settings' })}
        onCreated={handleCreatedDepot}
      />

      <FollowupDialog
        open={followupDepotId != null}
        depotId={followupDepotId}
        onClose={() => setFollowupDepotId(null)}
        onSaved={handleFollowupSaved}
      />
    </div>
  );
}
