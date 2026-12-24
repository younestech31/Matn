import { useEffect, useState, type KeyboardEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeMetaResponse, CeModeleDetail, CeModeleSummary } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { ConfirmDeleteDialog } from '../../components/dialogs/ConfirmDeleteDialog';
import { ModelEditorDialog } from '../../components/dialogs/ModelEditorDialog';
import { ClockIcon, DocIcon, PlusIcon, SearchIcon } from '../../components/Icons';
import { useAppState, type ModelsFilterState } from '../../state/appState';

interface ModelsProps {
  meta?: CeMetaResponse;
}

/**
 * Contract Models library screen migrated from web/js/views/models.js.
 * Model filtering, clause/variable parsing, duplication, and deletion guards
 * remain strictly in Python.
 */
export function Models({ meta }: ModelsProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { state, dispatch } = useAppState();
  const applied = state.modelsFilter;

  const [queryInput, setQueryInput] = useState(applied.query);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingModel, setEditingModel] = useState<CeModeleDetail | null>(null);
  const [deletingModel, setDeletingModel] = useState<CeModeleSummary | null>(null);
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; message: string } | null>(null);

  useEffect(() => {
    setQueryInput(applied.query);
  }, [applied.query]);

  const modelsQuery = useQuery({
    queryKey: ceQueryKeys.models(applied.query, applied.typeLabel),
    queryFn: () =>
      api.modelsList({
        query: applied.query,
        type_label: applied.typeLabel,
      }),
  });

  const editFetchMutation = useMutation({
    mutationFn: (modeleId: number) => api.modeleGet(modeleId),
    onSuccess: (detail) => {
      setFeedback(null);
      setEditingModel(detail);
      setEditorOpen(true);
    },
    onError: (err) => {
      setFeedback({
        kind: 'error',
        message: getErrorMessage(err, 'تعذّر تحميل تفاصيل نموذج العقد'),
      });
    },
  });

  const duplicateMutation = useMutation({
    mutationFn: (modeleId: number) => api.modeleDuplicate(modeleId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.modelsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      setFeedback({ kind: 'ok', message: 'تم نسخ نموذج العقد' });
    },
    onError: (err) => {
      setFeedback({
        kind: 'error',
        message: getErrorMessage(err, 'تعذّر نسخ نموذج العقد'),
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (modeleId: number) => api.modeleDelete(modeleId),
    onSuccess: async () => {
      setDeletingModel(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.modelsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.meta() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      setFeedback({ kind: 'ok', message: 'تم حذف نموذج العقد' });
    },
    onError: (err) => {
      setDeletingModel(null);
      setFeedback({
        kind: 'error',
        message: getErrorMessage(err, 'تعذّر حذف نموذج العقد'),
      });
    },
  });

  function applyFilters(next?: Partial<ModelsFilterState>) {
    setFeedback(null);
    dispatch({
      type: 'setModelsFilter',
      filter: {
        query: next?.query !== undefined ? next.query : queryInput.trim(),
        typeLabel: next?.typeLabel !== undefined ? next.typeLabel : applied.typeLabel,
      },
    });
  }

  function handleSearchKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      applyFilters();
    }
  }

  function handleOpenCreate() {
    setFeedback(null);
    setEditingModel(null);
    setEditorOpen(true);
  }

  function handleSavedModel(_modele: CeModeleDetail, isEdit: boolean) {
    setFeedback({
      kind: 'ok',
      message: isEdit ? 'تم تحديث نموذج العقد' : 'تم إنشاء نموذج العقد وحفظه',
    });
  }

  const rows = modelsQuery.data?.rows ?? [];
  const actTypes = meta?.act_types ?? [];
  const actionBusy =
    editFetchMutation.isPending || duplicateMutation.isPending || deleteMutation.isPending;

  return (
    <div className="ce-screen">
      <div className="ce-screen-inner">
        <div className="ce-head">
          <div>
            <h1>نماذج العقود</h1>
            <p>مكتبة البنود والصياغات القانونية القابلة للإنشاء والتعديل والحفظ وإعادة الاستخدام في المسوّدات</p>
          </div>
          <div className="ce-actions">
            <button
              className="btn outline"
              type="button"
              onClick={() => {
                setFeedback(null);
                void modelsQuery.refetch();
              }}
              disabled={modelsQuery.isFetching}
            >
              <ClockIcon size={15} />
              <span>{modelsQuery.isFetching ? 'جارٍ التحديث...' : 'تحديث'}</span>
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={() =>
                dispatch({ type: 'navigate', screen: 'settings', settingsAnchor: 'library' })
              }
            >
              <DocIcon size={15} />
              <span>القوالب المرجعية في الإعدادات</span>
            </button>
            <button
              className="btn primary"
              type="button"
              onClick={handleOpenCreate}
              disabled={actionBusy}
            >
              <PlusIcon size={15} />
              <span>نموذج عقد جديد</span>
            </button>
          </div>
        </div>

        <div className="notice matn-models-sep-notice">
          <strong>فصل واضح بين المفهومين:</strong> «<strong>النموذج</strong>» هنا هو نصّ العقد وبنوده (
          <code># بند</code> و<code>[متغير]</code>) ويُدار بالكامل من هنا دون أي قيم شخصية. أما «
          <strong>القالب المرجعي</strong>» فهو إطار Word الرسمي الموحّد في محرك Python (الترويسة والخاتمة والخطوط) ولا يتغيّر إلا برمجيًا أو خارج البرنامج.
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

        <section className="ce-card" aria-label="قائمة نماذج العقود">
          <div className="ce-filters">
            <input
              type="search"
              aria-label="بحث في نماذج العقود"
              placeholder="ابحث باسم النموذج أو بنوده أو متغيراته…"
              value={queryInput}
              onChange={(e) => setQueryInput(e.target.value)}
              onKeyDown={handleSearchKeyDown}
            />
            <select
              aria-label="تصفية حسب نوع العقد"
              value={applied.typeLabel}
              onChange={(e) => applyFilters({ typeLabel: e.target.value })}
            >
              <option value="">كل أنواع العقود</option>
              {actTypes.map((typeOption) => (
                <option key={typeOption} value={typeOption}>
                  {typeOption}
                </option>
              ))}
            </select>
            <button
              className="btn outline small"
              type="button"
              onClick={() => applyFilters()}
              disabled={modelsQuery.isFetching}
            >
              <SearchIcon size={15} />
              <span>تصفية</span>
            </button>
          </div>

          {modelsQuery.isPending ? (
            <div className="ce-empty" aria-busy="true">
              جارٍ تحميل نماذج العقود...
            </div>
          ) : modelsQuery.isError ? (
            <div className="matn-reception-error" role="alert">
              <div className="notice warm">
                {getErrorMessage(modelsQuery.error, 'تعذّر تحميل نماذج العقود')}
              </div>
              <button
                className="btn outline small"
                type="button"
                onClick={() => void modelsQuery.refetch()}
                disabled={modelsQuery.isFetching}
              >
                <ClockIcon size={15} />
                <span>إعادة المحاولة</span>
              </button>
            </div>
          ) : rows.length > 0 ? (
            <div className="ce-table-wrap">
              <table className="ce-table matn-models-table">
                <thead>
                  <tr>
                    <th>اسم النموذج</th>
                    <th>نوع العقد</th>
                    <th>البنود</th>
                    <th>المتغيرات</th>
                    <th>المصدر</th>
                    <th>المسوّدات المرتبطة</th>
                    <th className="matn-dash-actions-col matn-reception-sticky-col">إجراءات</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((modele) => {
                    const vars = modele.variables ?? [];
                    const varsPreview = vars.slice(0, 4).join(' · ') || 'بلا متغيرات';
                    const isLocal = modele.source === 'local';
                    const draftsCount = modele.drafts_count ?? 0;
                    return (
                      <tr key={modele.id}>
                        <td>
                          <strong>{modele.label}</strong>
                          <div className="muted matn-models-vars-preview">
                            {varsPreview}
                            {vars.length > 4 ? ' …' : ''}
                          </div>
                        </td>
                        <td>{modele.type_label}</td>
                        <td className="num">{modele.clause_count ?? 0}</td>
                        <td className="num">{modele.variable_count ?? 0}</td>
                        <td>
                          <span className={`ce-tag ${isLocal ? 'ok' : ''}`}>
                            {isLocal ? 'محلي' : 'افتراضي'}
                          </span>
                        </td>
                        <td>
                          {draftsCount > 0 ? (
                            <span className="ce-tag warn">{draftsCount}</span>
                          ) : (
                            <span className="muted">0</span>
                          )}
                        </td>
                        <td className="matn-reception-sticky-col">
                          <div className="inline matn-models-actions">
                            <button
                              className="btn outline small"
                              type="button"
                              aria-label={`تحرير ${modele.label}`}
                              disabled={actionBusy}
                              onClick={() => {
                                setFeedback(null);
                                editFetchMutation.mutate(modele.id);
                              }}
                            >
                              تحرير
                            </button>
                            <button
                              className="btn outline small"
                              type="button"
                              aria-label={`نسخ ${modele.label}`}
                              disabled={actionBusy}
                              onClick={() => {
                                setFeedback(null);
                                duplicateMutation.mutate(modele.id);
                              }}
                            >
                              نسخ
                            </button>
                            <button
                              className="btn outline small redText"
                              type="button"
                              aria-label={`حذف ${modele.label}`}
                              title={draftsCount > 0 ? 'مرتبط بمسوّدات قائمة — لا يمكن حذفه' : undefined}
                              disabled={actionBusy}
                              onClick={() => {
                                setFeedback(null);
                                setDeletingModel(modele);
                              }}
                            >
                              حذف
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
            <div className="ce-empty">
              لا توجد نماذج عقود مطابقة. انقر «نموذج عقد جديد» أو احفظ صياغة من محرر الملف.
            </div>
          )}
        </section>
      </div>

      <ModelEditorDialog
        open={editorOpen}
        modele={editingModel}
        actTypes={actTypes}
        onClose={() => {
          setEditorOpen(false);
          setEditingModel(null);
        }}
        onSaved={handleSavedModel}
      />

      <ConfirmDeleteDialog
        open={deletingModel != null}
        title={deletingModel ? `حذف نموذج العقد: ${deletingModel.label}` : 'حذف نموذج العقد'}
        message="هل تريد حذف هذا النموذج؟ لا تتأثر قوالب Word المرجعية أبدًا."
        confirmLabel="تأكيد الحذف"
        busy={deleteMutation.isPending}
        onCancel={() => setDeletingModel(null)}
        onConfirm={() => {
          if (deletingModel && !deleteMutation.isPending) {
            deleteMutation.mutate(deletingModel.id);
          }
        }}
      />
    </div>
  );
}
