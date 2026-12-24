import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys, normalizeDepotDetail } from '../../api/ceApi';
import type {
  CeClause,
  CeClauseAlign,
  CeDepotDetailResponse,
  CeDocxImportPreview,
  CeMetaResponse,
  CeVariable,
  CeWorkingCopySaveResult,
} from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import {
  CheckCircleIcon,
  CopyIcon,
  DateIcon,
  DocIcon,
  DownloadIcon,
  HouseIcon,
  ListCheckIcon,
  ListIcon,
  PlusIcon,
  PrintIcon,
  SaveIcon,
  SettingsIcon,
} from '../../components/Icons';
import { BackupDialog } from '../../components/dialogs/BackupDialog';
import { FollowupDialog } from '../../components/dialogs/FollowupDialog';
import { NewDepotDialog } from '../../components/dialogs/NewDepotDialog';
import { stateTagClass } from '../../lib/format';
import { useAppState } from '../../state/appState';
import { EditorFieldsRail } from './EditorFieldsRail';
import { EditorOutlineRail } from './EditorOutlineRail';
import {
  EditorPaperWorkspace,
  type MdSelectionRange,
  type TafqeetCacheEntry,
} from './EditorPaperWorkspace';
import {
  ClauseDialog,
  ClauseOptionsDialog,
  ClauseRuleDialog,
  InsertVariableDialog,
} from './dialogs/ClauseDialogs';
import { ClauseLibraryDialog } from './dialogs/ClauseLibraryDialog';
import { DocxImportDialog } from './dialogs/DocxImportDialog';
import { GrammarDialog } from './dialogs/GrammarDialog';
import {
  ApproveDialog,
  AuthoringHelpDialog,
  DeliveryDialog,
  ExportDialog,
  IntegrationDialog,
  PreserveExternalWorkingCopyDialog,
  PreviewReportForDepotDialog,
  ReasonDialog,
  ReceiptHistoryDialog,
  RevisionsDialog,
  SnapshotDiffDialog,
  SnapshotsDialog,
  TimelineDialog,
} from './dialogs/LifecycleDialogs';
import { LinguistDialog } from './dialogs/LinguistDialog';
import { PartiesDialog } from './dialogs/PartiesDialog';
import { SaveModelDialog } from './dialogs/SaveModelDialog';
import { SigningDatesDialog } from './dialogs/SigningDatesDialog';
import { VarPropertiesDialog } from './dialogs/VarPropertiesDialog';

const DRAFTED_STATES = new Set(['DRAFTED', 'APPROVED', 'INDEXED', 'EXPORTED']);
const ALIGN_OPTIONS: CeClauseAlign[] = ['right', 'justify', 'center', 'left'];

type ActiveModalState =
  | { kind: 'none' }
  | { kind: 'clause'; mode: 'add' | 'edit'; pos: number | null; clause: CeClause | null }
  | { kind: 'clauseMenu'; clause: CeClause }
  | { kind: 'clauseRule'; clause: CeClause }
  | { kind: 'insertVar' }
  | { kind: 'varProps'; variable: CeVariable }
  | { kind: 'parties' }
  | { kind: 'grammar' }
  | { kind: 'linguist' }
  | { kind: 'docxImport'; preview: CeDocxImportPreview }
  | { kind: 'clauseLib' }
  | { kind: 'saveModel' }
  | { kind: 'backup' }
  | { kind: 'signingDates' }
  | { kind: 'approve' }
  | { kind: 'newRev' }
  | { kind: 'preserveWc' }
  | { kind: 'export' }
  | { kind: 'integration'; integrationKind: 'registration' | 'publication' }
  | { kind: 'delivery' }
  | { kind: 'receiptHist'; deliveryId: number }
  | { kind: 'snapshots' }
  | { kind: 'snapshotDiff'; fromRev: number }
  | { kind: 'revisions' }
  | { kind: 'previewReport' }
  | { kind: 'followup' }
  | { kind: 'timeline' }
  | { kind: 'help' }
  | { kind: 'newDepot' };

export function Editor({ meta }: { meta: CeMetaResponse }) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { state, dispatch } = useAppState();

  const [editorMode, setEditorMode] = useState<'paper' | 'markdown' | 'lifecycle'>('paper');
  const [leftTab, setLeftTab] = useState<'vars' | 'audit'>('vars');
  const [zoom, setZoom] = useState(1);
  const [activeClausePos, setActiveClausePos] = useState(0);
  const [varSearch, setVarSearch] = useState('');
  const [draftMd, setDraftMd] = useState('');
  const [dirtyMd, setDirtyMd] = useState(false);
  const [liveVarValues, setLiveVarValues] = useState<Record<string, string>>({});
  const [tafqeetCache, setTafqeetCache] = useState<Record<string, TafqeetCacheEntry>>({});
  const [mobileDrawer, setMobileDrawer] = useState<'outline' | 'fields' | null>(null);
  const [notice, setNotice] = useState<{ text: string; kind: 'ok' | 'error' } | null>(null);
  const [activeModal, setActiveModal] = useState<ActiveModalState>({ kind: 'none' });

  const mdEditorRef = useRef<HTMLTextAreaElement | null>(null);
  const mdSelectionRef = useRef<MdSelectionRange>({ start: 0, end: 0 });
  const varSearchInputRef = useRef<HTMLInputElement | null>(null);
  const varInputRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const tafqeetInflightRef = useRef<Set<string>>(new Set());

  const showNotice = useCallback((text: string, kind: 'ok' | 'error' = 'ok') => {
    setNotice({ text, kind });
  }, []);

  // Consume navigation-level notices once if passed from Reception/Dashboard
  useEffect(() => {
    if (state.notice) {
      setNotice({ text: state.notice, kind: 'ok' });
      dispatch({ type: 'notify', message: null });
    }
  }, [state.notice, dispatch]);

  // Keep global editorDirty synchronized for screen & depot navigation guard
  useEffect(() => {
    dispatch({ type: 'setEditorDirty', dirty: dirtyMd });
  }, [dirtyMd, dispatch]);

  useEffect(() => {
    return () => {
      dispatch({ type: 'setEditorDirty', dirty: false });
    };
  }, [dispatch]);

  const depotsQuery = useQuery({
    queryKey: ceQueryKeys.depotsAll(),
    queryFn: () => api.searchDepots({ limit: 200 }),
  });

  const depots = depotsQuery.data?.rows ?? [];

  const resolvedDepotId = useMemo(() => {
    if (state.selectedDepotId != null) return state.selectedDepotId;
    if (depots.length === 0) return null;
    const withDraft = depots.find((d) => DRAFTED_STATES.has(d.state));
    return (withDraft || depots[0]).id;
  }, [state.selectedDepotId, depots]);

  // Sync resolved initial depotId into global state so #activeDepotSel dirty guard triggers reliably
  useEffect(() => {
    if (state.selectedDepotId == null && resolvedDepotId != null) {
      dispatch({ type: 'navigate', screen: 'editor', depotId: resolvedDepotId, force: true });
    }
  }, [state.selectedDepotId, resolvedDepotId, dispatch]);

  // Reset local editor buffers when switching depots
  const prevDepotIdRef = useRef<number | null>(null);
  useEffect(() => {
    if (prevDepotIdRef.current !== resolvedDepotId) {
      prevDepotIdRef.current = resolvedDepotId;
      setDirtyMd(false);
      setDraftMd('');
      setLiveVarValues({});
      setTafqeetCache({});
      tafqeetInflightRef.current.clear();
      setActiveClausePos(0);
      setVarSearch('');
      setMobileDrawer(null);
      setActiveModal({ kind: 'none' });
    }
  }, [resolvedDepotId]);

  const detailQuery = useQuery({
    queryKey: ceQueryKeys.depotDetail(resolvedDepotId ?? -1),
    queryFn: () => api.depotDetail(resolvedDepotId as number),
    enabled: resolvedDepotId != null,
  });

  const detail = detailQuery.data;

  // Sync markdown when not dirty
  useEffect(() => {
    if (!detail) return;
    if (!dirtyMd) {
      const serverMd = detail.draft?.markdown ?? '';
      setDraftMd(serverMd);
      mdSelectionRef.current = { start: serverMd.length, end: serverMd.length };
    }
  }, [detail, dirtyMd]);

  // Seed liveVarValues from server variables without clobbering currently focused variable input
  useEffect(() => {
    if (!detail) return;
    const focusedName =
      document.activeElement instanceof HTMLInputElement
        ? document.activeElement.getAttribute('data-var-input')
        : null;
    setLiveVarValues((prev) => {
      const next: Record<string, string> = {};
      for (const v of detail.variables ?? []) {
        if (focusedName && focusedName === v.name && v.name in prev) {
          next[v.name] = prev[v.name];
        } else {
          next[v.name] = v.value ?? '';
        }
      }
      return next;
    });
  }, [detail]);

  // Collect all unique (kind, value) tafqeet requests needed for amount/area fields and paper chips
  const neededTafqeetPairs = useMemo(() => {
    if (!detail) return [];
    const pairs = new Map<string, { kind: string; value: string }>();

    for (const v of detail.variables ?? []) {
      if (v.vtype !== 'amount' && v.vtype !== 'area') continue;
      const val = String(
        (v.name in liveVarValues ? liveVarValues[v.name] : v.value) ?? '',
      ).trim();
      if (!val) continue;
      const key = `${v.vtype}:${val}`;
      pairs.set(key, { kind: v.vtype, value: val });
    }

    for (const clause of detail.clauses ?? []) {
      for (const seg of clause.segments ?? []) {
        if (seg.type !== 'variable' || !seg.tafqeet_kind) continue;
        const name = seg.name || '';
        const val = String(
          (name in liveVarValues ? liveVarValues[name] : seg.value) ?? '',
        ).trim();
        if (!val) continue;
        const key = `${seg.tafqeet_kind}:${val}`;
        pairs.set(key, { kind: seg.tafqeet_kind, value: val });
      }
    }

    return Array.from(pairs.entries());
  }, [detail, liveVarValues]);

  // Resolve missing tafqeet pairs through Python engine cleanly (debounced 120ms for typing)
  useEffect(() => {
    const missing = neededTafqeetPairs.filter(
      ([key]) => !(key in tafqeetCache) && !tafqeetInflightRef.current.has(key),
    );
    if (missing.length === 0) return;

    const timer = window.setTimeout(() => {
      for (const [key, pair] of missing) {
        if (tafqeetInflightRef.current.has(key)) continue;
        tafqeetInflightRef.current.add(key);
        setTafqeetCache((prev) =>
          key in prev ? prev : { ...prev, [key]: { status: 'loading' } },
        );
        void api
          .tafqeet(pair.kind, pair.value)
          .then((res) => {
            tafqeetInflightRef.current.delete(key);
            setTafqeetCache((prev) => ({
              ...prev,
              [key]: { status: 'ready', text: res.text, normalized: res.normalized },
            }));
          })
          .catch((err) => {
            tafqeetInflightRef.current.delete(key);
            setTafqeetCache((prev) => ({
              ...prev,
              [key]: {
                status: 'error',
                error: getErrorMessage(err, 'قيمة غير صالحة'),
              },
            }));
          });
      }
    }, 120);

    return () => window.clearTimeout(timer);
  }, [api, neededTafqeetPairs, tafqeetCache]);

  const applyDetailView = useCallback(
    async (
      nextView?: CeDepotDetailResponse,
      message?: string,
      options?: { resetDirty?: boolean },
    ) => {
      if (options?.resetDirty) {
        setDirtyMd(false);
      }
      if (nextView && resolvedDepotId != null) {
        queryClient.setQueryData(
          ceQueryKeys.depotDetail(resolvedDepotId),
          normalizeDepotDetail(nextView),
        );
      }
      if (message) {
        showNotice(message, 'ok');
      }
      await Promise.all([
        resolvedDepotId != null
          ? queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotDetail(resolvedDepotId) })
          : Promise.resolve(),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
    },
    [queryClient, resolvedDepotId, showNotice],
  );

  // Mutations
  const loadDemoMutation = useMutation({
    mutationFn: () => api.loadDemoData(),
    onSuccess: async (res) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
        queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
      ]);
      dispatch({ type: 'navigate', screen: 'editor', depotId: res.depot_id, force: true });
      showNotice('تم تحميل ملف تجريبي للمعاينة', 'ok');
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر تحميل البيانات التجريبية'), 'error'),
  });

  const startDraftMutation = useMutation({
    mutationFn: (params: { modeleId?: number; blank?: boolean }) => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      if (params.modeleId != null) {
        return api.startDraft({ depot_id: resolvedDepotId, modele_id: params.modeleId });
      }
      return api.startDraft({
        depot_id: resolvedDepotId,
        markdown:
          '# موضوع العقد\nتم الاتفاق بين [الطرف الأول] و[الطرف الثاني] بتاريخ [تاريخ العقد].\n\n# الثمن\nحدد الثمن الإجمالي بمبلغ [مبلغ العقد].',
      });
    },
    onSuccess: async (view, params) => {
      setEditorMode(params.blank ? 'markdown' : 'paper');
      await applyDetailView(
        view,
        params.blank ? 'تم إنشاء مسوّدة جديدة' : 'تم إنشاء المسوّدة من النموذج',
        { resetDirty: true },
      );
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر بدء المسوّدة'), 'error'),
  });

  const saveDraftMutation = useMutation({
    mutationFn: () => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.saveDraft(resolvedDepotId, draftMd, 'حفظ من المحرر');
    },
    onSuccess: async (view) => {
      await applyDetailView(view, 'تم حفظ المسوّدة وتوليد لقطة إصدار', { resetDirty: true });
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر حفظ المسوّدة'), 'error'),
  });

  const setVariableMutation = useMutation({
    mutationFn: (params: { name: string; value: string; vtype?: string }) => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.setVariable({
        depot_id: resolvedDepotId,
        name: params.name,
        value: params.value,
        ...(params.vtype !== undefined ? { vtype: params.vtype } : {}),
      });
    },
    onSuccess: async (view, params) => {
      const msg =
        params.vtype !== undefined
          ? `تم تحديث نوع «${params.name}»`
          : `تم حفظ المتغير «${params.name}»`;
      await applyDetailView(view, msg);
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر حفظ المتغير'), 'error'),
  });

  const moveClauseMutation = useMutation({
    mutationFn: ({ fromPos, toPos }: { fromPos: number; toPos: number }) => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.clauseMove(resolvedDepotId, fromPos, toPos);
    },
    onSuccess: async (view) => {
      await applyDetailView(view, 'تم إعادة ترتيب البنود', { resetDirty: true });
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر نقل البند'), 'error'),
  });

  const alignClauseMutation = useMutation({
    mutationFn: ({ pos, align }: { pos: number; align: CeClauseAlign }) => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.clauseSetMeta(resolvedDepotId, pos, align);
    },
    onSuccess: async (view) => {
      await applyDetailView(view);
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر تحديث المحاذاة'), 'error'),
  });

  const undoSnapshotMutation = useMutation({
    mutationFn: (revision: number) => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.restoreSnapshot(resolvedDepotId, revision);
    },
    onSuccess: async (view) => {
      await applyDetailView(view, 'تم التراجع باستعادة اللقطة السابقة كإصدار جديد', {
        resetDirty: true,
      });
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر التراجع للقطة السابقة'), 'error'),
  });

  const indexActeMutation = useMutation({
    mutationFn: () => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      return api.indexActe(resolvedDepotId);
    },
    onSuccess: async (view) => {
      await applyDetailView(view, 'تمت فهرسة العقد وتسجيله في سلسلة الترقيم');
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر فهرسة العقد'), 'error'),
  });

  const announceWorkingCopySaved = useCallback(
    (res: CeWorkingCopySaveResult) => {
      const action = res.file?.action;
      if (action === 'reused') {
        showNotice('نسخة العمل الحالية مطابقة وموجودة بالفعل — لم يُنشأ ملف مكرر', 'ok');
      } else if (action === 'updated') {
        showNotice('تم تحديث نسخة العمل الحالية في مسارها المحلي الثابت', 'ok');
      } else {
        showNotice('تم إنشاء نسخة العمل المحلية للمراجعة (دون تجميد المسوّدة)', 'ok');
      }
    },
    [showNotice],
  );

  const workingCopyMutation = useMutation({
    mutationFn: async () => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      if (dirtyMd) {
        await api.saveDraft(resolvedDepotId, draftMd, 'حفظ قبل تحديث نسخة العمل');
        setDirtyMd(false);
      }
      return api.saveWorkingCopy(resolvedDepotId, 'acte', { backupExternal: false });
    },
    onSuccess: async (res) => {
      announceWorkingCopySaved(res);
      await applyDetailView(res.view);
    },
    onError: (err) => {
      const msg = getErrorMessage(err, 'تعذّر تحديث نسخة العمل');
      if (msg.includes('الاحتفاظ بنسخة خارجية والتحديث')) {
        setActiveModal({ kind: 'preserveWc' });
        return;
      }
      showNotice(msg, 'error');
    },
  });

  const docxImportPickMutation = useMutation({
    mutationFn: async () => {
      if (resolvedDepotId == null) throw new Error('لا يوجد ملف محدد');
      const picked = await api.adapter.pickOpenFile({
        caption: 'اختر ملف Word للاستيراد',
        accept: '.docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        filter: 'مستندات Word (*.docx)',
      });
      if (!picked) return null;
      return api.docxImportPreview({
        filename: picked.filename,
        source_path: picked.source_path,
        depot_id: resolvedDepotId,
      });
    },
    onSuccess: (preview) => {
      if (preview) {
        setActiveModal({ kind: 'docxImport', preview });
      }
    },
    onError: (err) => showNotice(getErrorMessage(err, 'تعذّر قراءة ملف Word'), 'error'),
  });

  const busy =
    loadDemoMutation.isPending ||
    startDraftMutation.isPending ||
    saveDraftMutation.isPending ||
    setVariableMutation.isPending ||
    moveClauseMutation.isPending ||
    alignClauseMutation.isPending ||
    undoSnapshotMutation.isPending ||
    indexActeMutation.isPending ||
    workingCopyMutation.isPending ||
    docxImportPickMutation.isPending;

  const insertTokenInMarkdown = useCallback(
    (token: string, selectInsideBrackets = false) => {
      const sel = mdSelectionRef.current;
      const start = Math.max(0, Math.min(sel.start, draftMd.length));
      const end = Math.max(start, Math.min(sel.end, draftMd.length));
      const nextMd = draftMd.slice(0, start) + token + draftMd.slice(end);
      setDraftMd(nextMd);
      setDirtyMd(true);
      const nextStart = selectInsideBrackets ? start + 1 : start + token.length;
      const nextEnd = selectInsideBrackets ? start + token.length - 1 : start + token.length;
      mdSelectionRef.current = { start: nextStart, end: nextEnd };
      window.requestAnimationFrame(() => {
        const el = mdEditorRef.current;
        if (!el) return;
        el.focus();
        el.setSelectionRange(nextStart, nextEnd);
      });
    },
    [draftMd],
  );

  // Loading depots
  if (depotsQuery.isPending) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <section className="ce-card" aria-busy="true">
            <p className="muted">جارٍ تحميل قائمة ملفات العقود...</p>
          </section>
        </div>
      </div>
    );
  }

  if (depotsQuery.isError) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <section className="ce-card" role="alert">
            <div className="notice warm">
              {getErrorMessage(depotsQuery.error, 'تعذّر جلب قائمة ملفات العقود')}
            </div>
            <button
              className="btn outline small"
              type="button"
              style={{ marginTop: 10 }}
              onClick={() => void depotsQuery.refetch()}
            >
              إعادة المحاولة
            </button>
          </section>
        </div>
      </div>
    );
  }

  // Empty DB state
  if (resolvedDepotId == null) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          {notice ? (
            <div
              className={`matn-editor-banner${notice.kind === 'error' ? ' warm' : ''}`}
              role="status"
              style={{ marginBottom: 14, borderRadius: 10 }}
            >
              <span className={`matn-editor-banner-msg ${notice.kind}`}>{notice.text}</span>
              <button
                className="btn ghost small"
                type="button"
                onClick={() => setNotice(null)}
              >
                إغلاق
              </button>
            </div>
          ) : null}

          <div className="ce-card ce-empty">
            <h2>لا توجد ملفات عقود بعد</h2>
            <p>
              تبدأ قاعدة المكتب نظيفة دون بيانات وهمية. سجّل ملف إيداع جديد لتبدأ الصياغة، أو أضف
              بيانات تجريبية للمعاينة.
            </p>
            <div
              className="inline"
              style={{ gap: 10, justifyContent: 'center', flexWrap: 'wrap', marginTop: 14 }}
            >
              <button
                className="btn primary"
                type="button"
                id="emptyNewBtn"
                disabled={busy}
                onClick={() => setActiveModal({ kind: 'newDepot' })}
              >
                <PlusIcon size={16} />
                <span>إيداع جديد</span>
              </button>
              <button
                className="btn outline"
                type="button"
                id="emptyIdentityBtn"
                onClick={() => dispatch({ type: 'navigate', screen: 'settings' })}
              >
                <HouseIcon size={16} />
                <span>إعداد هوية المكتب</span>
              </button>
              <button
                className="btn ghost"
                type="button"
                id="emptyLoadDemoBtn"
                disabled={busy}
                onClick={() => loadDemoMutation.mutate()}
              >
                <DocIcon size={16} />
                <span>{loadDemoMutation.isPending ? 'جارٍ التحميل...' : 'تحميل بيانات تجريبية'}</span>
              </button>
            </div>
          </div>

          <NewDepotDialog
            open={activeModal.kind === 'newDepot'}
            actTypes={meta.act_types ?? ['بيع عقار']}
            onClose={() => setActiveModal({ kind: 'none' })}
            onGoToSettings={() => dispatch({ type: 'navigate', screen: 'settings' })}
            onCreated={(res) => {
              const refNo = res.view?.depot?.ref_no ?? res.depot_id;
              dispatch({ type: 'navigate', screen: 'editor', depotId: res.depot_id, force: true });
              showNotice(`تم إنشاء الملف #${refNo}`, 'ok');
            }}
          />
        </div>
      </div>
    );
  }

  // Loading selected depot details
  if (detailQuery.isPending || !detail) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <section className="ce-card" aria-busy="true">
            <p className="muted">جارٍ تحميل بيانات الملف #{resolvedDepotId}...</p>
          </section>
        </div>
      </div>
    );
  }

  if (detailQuery.isError) {
    return (
      <div className="ce-screen">
        <div className="ce-screen-inner">
          <section className="ce-card" role="alert">
            <div className="notice warm">
              {getErrorMessage(detailQuery.error, 'تعذّر تحميل تفاصيل الملف')}
            </div>
            <div className="inline" style={{ gap: 8, marginTop: 10 }}>
              <button
                className="btn outline small"
                type="button"
                onClick={() => void detailQuery.refetch()}
              >
                إعادة المحاولة
              </button>
              <button
                className="btn outline small"
                type="button"
                onClick={() => dispatch({ type: 'navigate', screen: 'reception', force: true })}
              >
                العودة للاستقبال
              </button>
            </div>
          </section>
        </div>
      </div>
    );
  }

  const depot = detail.depot;
  const acte = detail.acte ?? null;
  const draft = detail.draft ?? null;
  const clauses = detail.clauses ?? [];
  const isFrozen = Boolean(draft && draft.frozen);
  const wc = detail.working_copy ?? {};
  const signing = detail.signing ?? {};
  const signingCount = (signing.dates ?? detail.signing_dates ?? []).length;
  const approvable = Boolean(detail.readiness?.approvable);

  const handleChipClick = (varName: string) => {
    setLeftTab('vars');
    setVarSearch('');
    setMobileDrawer('fields');
    window.requestAnimationFrame(() => {
      const target = varInputRefs.current[varName];
      if (target) {
        target.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
        target.focus();
        target.select();
      }
    });
  };

  const handleGotoClause = (pos: number) => {
    setActiveClausePos(pos);
    setEditorMode('paper');
    setMobileDrawer(null);
    window.requestAnimationFrame(() => {
      document.getElementById(`clause-${pos}`)?.scrollIntoView?.({
        block: 'start',
        behavior: 'smooth',
      });
    });
  };

  return (
    <div className="matn-editor-shell">
      <div className="ce-file-strip">
        <div className="ce-file-meta">
          <select
            id="activeDepotSel"
            aria-label="اختر ملف العقد"
            value={resolvedDepotId}
            onChange={(event) => {
              const nextId = Number(event.target.value);
              if (Number.isFinite(nextId)) {
                dispatch({ type: 'navigate', screen: 'editor', depotId: nextId });
              }
            }}
          >
            {depots.map((d) => (
              <option key={d.id} value={d.id}>
                #{d.ref_no} — {d.party1 || ''}
                {d.party2 ? ` × ${d.party2}` : ''}
              </option>
            ))}
          </select>

          <span className={`ce-tag ${stateTagClass(depot.state)}`}>
            {detail.state_label || depot.state}
          </span>

          {draft ? (
            <span className="ce-tag gold">
              الإصدار R{draft.revision_no || 1}
              {isFrozen ? ' · مقفول' : ''}
            </span>
          ) : null}

          {draft && !isFrozen ? (
            wc.up_to_date ? (
              <span className="ce-tag ok" title="بصمة نسخة العمل مطابقة للمسوّدة الحالية">
                نسخة العمل مطابقة
              </span>
            ) : wc.downloaded ? (
              <span className="ce-tag bad" title={wc.reason || ''}>
                نسخة العمل منتهية بعد التعديل
              </span>
            ) : (
              <span className="ce-tag warn">نسخة العمل غير محمّلة</span>
            )
          ) : null}

          {acte ? (
            <span className="muted">
              فهرس: <bdi dir="ltr">{acte.repertoire}</bdi>
            </span>
          ) : (
            <span className="muted">
              {depot.is_approved ? 'معتمد — بانتظار الفهرسة' : 'قبل الفهرسة'}
            </span>
          )}
        </div>

        <div className="inline" style={{ gap: 8, flexWrap: 'wrap' }}>
          <div className="ce-seg" role="tablist" aria-label="أوضاع التحرير">
            <button
              type="button"
              role="tab"
              aria-selected={editorMode === 'paper'}
              data-mode="paper"
              className={editorMode === 'paper' ? 'on' : undefined}
              onClick={() => setEditorMode('paper')}
            >
              ورقة العقد
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={editorMode === 'markdown'}
              data-mode="markdown"
              className={editorMode === 'markdown' ? 'on' : undefined}
              onClick={() => setEditorMode('markdown')}
            >
              تحرير النص
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={editorMode === 'lifecycle'}
              data-mode="lifecycle"
              className={editorMode === 'lifecycle' ? 'on' : undefined}
              onClick={() => setEditorMode('lifecycle')}
            >
              المراحل والوثائق
            </button>
          </div>

          {draft ? (
            <button
              className="btn outline small"
              type="button"
              id="btnPrintA4"
              title="معاينة وطباعة A4"
              onClick={() =>
                showNotice('الطباعة والإخراج المعتمد يتمان عبر تصدير Word / PDF من محرك مَتْن', 'ok')
              }
            >
              <PrintIcon size={15} />
              <span>طباعة</span>
            </button>
          ) : null}

          {draft && !isFrozen ? (
            <>
              <button
                className="btn outline small"
                type="button"
                id="btnSaveDraft"
                disabled={busy}
                onClick={() => saveDraftMutation.mutate()}
              >
                <SaveIcon size={15} />
                <span>{dirtyMd ? 'حفظ التعديلات *' : 'حفظ المسوّدة'}</span>
              </button>
              <button
                className="btn outline small"
                type="button"
                id="btnSigningDates"
                title="ترتيب تواريخ الإمضاء وتحديد تاريخ العقد"
                onClick={() => setActiveModal({ kind: 'signingDates' })}
              >
                <DateIcon size={15} />
                <span>الإمضاء ({signingCount})</span>
              </button>
              <button
                className="btn outline small"
                type="button"
                id="btnDownloadWorkingCopy"
                title="توليد وتحميل نسخة عمل Word للمراجعة دون تجميد المسوّدة"
                disabled={busy}
                onClick={() => workingCopyMutation.mutate()}
              >
                <DownloadIcon size={15} />
                <span>نسخة العمل</span>
              </button>
              <button
                className={`btn ${approvable ? 'primary' : 'outline'} small`}
                type="button"
                id="btnApprove"
                title={
                  detail.readiness?.blocking?.[0]?.message ||
                  'اعتماد النسخة الموقّعة وتجميد المسوّدة'
                }
                onClick={() => setActiveModal({ kind: 'approve' })}
              >
                <CheckCircleIcon size={15} />
                <span>اعتماد</span>
              </button>
            </>
          ) : null}

          {draft && isFrozen ? (
            <button
              className="btn outline small"
              type="button"
              id="btnNewRev"
              onClick={() => setActiveModal({ kind: 'newRev' })}
            >
              <CopyIcon size={15} />
              <span>فتح مراجعة جديدة</span>
            </button>
          ) : null}

          {depot.is_approved && !depot.is_indexed ? (
            <button
              className="btn primary small"
              type="button"
              id="btnIndexNow"
              disabled={busy}
              onClick={() => indexActeMutation.mutate()}
            >
              <ListCheckIcon size={15} />
              <span>فهرسة العقد</span>
            </button>
          ) : null}

          {depot.is_approved && depot.is_indexed ? (
            <button
              className="btn primary small"
              type="button"
              id="btnExportDocx"
              onClick={() => setActiveModal({ kind: 'export' })}
            >
              <DownloadIcon size={15} />
              <span>تصدير رسمي</span>
            </button>
          ) : null}
        </div>
      </div>

      {notice ? (
        <div
          className="matn-editor-banner"
          role={notice.kind === 'error' ? 'alert' : 'status'}
        >
          <span className={`matn-editor-banner-msg ${notice.kind}`}>{notice.text}</span>
          <button className="btn ghost small" type="button" onClick={() => setNotice(null)}>
            إغلاق
          </button>
        </div>
      ) : null}

      <div className="phoneBar">
        <button
          className="btn outline small matn-phone-bar-btn"
          type="button"
          id="phoneOutlineBtn"
          onClick={() => setMobileDrawer((prev) => (prev === 'outline' ? null : 'outline'))}
        >
          <ListIcon size={15} />
          <span>فهرس البنود ({clauses.length})</span>
        </button>
        <button
          className="btn outline small matn-phone-bar-btn"
          type="button"
          id="phoneFieldsBtn"
          onClick={() => setMobileDrawer((prev) => (prev === 'fields' ? null : 'fields'))}
        >
          <SettingsIcon size={15} />
          <span>المتغيرات والتدقيق</span>
        </button>
      </div>

      <div className="desk">
        <div
          id="shade"
          hidden={mobileDrawer === null}
          onClick={() => setMobileDrawer(null)}
        />

        <EditorOutlineRail
          detail={detail}
          isFrozen={isFrozen}
          activeClausePos={activeClausePos}
          shownOnMobile={mobileDrawer === 'outline'}
          busy={busy}
          onCloseMobileDrawer={() => setMobileDrawer(null)}
          onGotoClause={handleGotoClause}
          onEditClause={(_pos, clause) => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'clause', mode: 'edit', pos: clause.position, clause });
          }}
          onOpenClauseMenu={(_pos, clause) => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'clauseMenu', clause });
          }}
          onMoveClause={(fromPos, toPos) => moveClauseMutation.mutate({ fromPos, toPos })}
          onAddClause={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'clause', mode: 'add', pos: null, clause: null });
          }}
          onSwitchMode={(mode) => {
            setEditorMode(mode);
            setMobileDrawer(null);
          }}
          onOpenParties={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'parties' });
          }}
          onOpenGrammar={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'grammar' });
          }}
          onOpenLinguist={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'linguist' });
          }}
          onOpenDocxImport={() => {
            setMobileDrawer(null);
            docxImportPickMutation.mutate();
          }}
          onOpenClauseLibrary={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'clauseLib' });
          }}
          onOpenSaveModel={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'saveModel' });
          }}
          onGoModels={() => dispatch({ type: 'navigate', screen: 'models' })}
          onOpenBackup={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'backup' });
          }}
          onOpenSigningDates={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'signingDates' });
          }}
          onOpenSnapshots={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'snapshots' });
          }}
          onOpenRevisions={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'revisions' });
          }}
          onOpenPreviewReport={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'previewReport' });
          }}
          onOpenFollowup={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'followup' });
          }}
          onOpenTimeline={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'timeline' });
          }}
          onGoReception={() => dispatch({ type: 'navigate', screen: 'reception' })}
          onOpenHelp={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'help' });
          }}
        />

        <EditorPaperWorkspace
          detail={detail}
          editorMode={editorMode}
          isFrozen={isFrozen}
          zoom={zoom}
          activeClausePos={activeClausePos}
          draftMd={draftMd}
          liveVarValues={liveVarValues}
          tafqeetCache={tafqeetCache}
          busy={busy}
          mdEditorRef={mdEditorRef}
          mdSelectionRef={mdSelectionRef}
          onZoomChange={setZoom}
          onDraftMdChange={(nextMd) => {
            setDraftMd(nextMd);
            setDirtyMd(true);
          }}
          onSwitchMode={setEditorMode}
          onStartFromModele={(modeleId) => startDraftMutation.mutate({ modeleId })}
          onStartBlank={() => startDraftMutation.mutate({ blank: true })}
          onUndoSnapshot={(revision) => undoSnapshotMutation.mutate(revision)}
          onToolbarBold={() => {
            if (editorMode === 'markdown' && !isFrozen) {
              const sel = mdSelectionRef.current;
              const start = Math.max(0, Math.min(sel.start, draftMd.length));
              const end = Math.max(start, Math.min(sel.end, draftMd.length));
              const selText = draftMd.slice(start, end) || 'نص عريض';
              const wrapped = `**${selText}**`;
              const nextMd = draftMd.slice(0, start) + wrapped + draftMd.slice(end);
              setDraftMd(nextMd);
              setDirtyMd(true);
              const cursor = start + wrapped.length;
              mdSelectionRef.current = { start: cursor, end: cursor };
              window.requestAnimationFrame(() => {
                mdEditorRef.current?.focus();
              });
            } else {
              showNotice('انتقل إلى «تحرير النص» لتنسيق نص عريض **...**', 'ok');
            }
          }}
          onCycleAlign={() => {
            if (clauses.length === 0) return;
            const targetPos = clauses.some((c) => c.position === activeClausePos)
              ? activeClausePos
              : clauses[0].position;
            const currentAlign = detail.clause_meta?.[String(targetPos)]?.align || 'right';
            const nextIdx = (ALIGN_OPTIONS.indexOf(currentAlign) + 1) % ALIGN_OPTIONS.length;
            alignClauseMutation.mutate({ pos: targetPos, align: ALIGN_OPTIONS[nextIdx] });
          }}
          onToolbarInsertVar={() => {
            if (editorMode === 'markdown' && !isFrozen) {
              insertTokenInMarkdown('[اسم المتغير]', true);
              return;
            }
            if (clauses.length === 0) return;
            setActiveModal({ kind: 'insertVar' });
          }}
          onToolbarInsertClause={() => {
            if (editorMode === 'markdown' && !isFrozen) {
              const snippet = '\n\n# عنوان البند الجديد\nنص البند مع [اسم المتغير].';
              const nextMd = draftMd + snippet;
              setDraftMd(nextMd);
              setDirtyMd(true);
              mdSelectionRef.current = { start: nextMd.length, end: nextMd.length };
              window.requestAnimationFrame(() => {
                mdEditorRef.current?.focus();
              });
            }
          }}
          onEditClause={(_pos, clause) =>
            setActiveModal({ kind: 'clause', mode: 'edit', pos: clause.position, clause })
          }
          onChipClick={handleChipClick}
          onOpenNewRevision={() => setActiveModal({ kind: 'newRev' })}
          onGoModels={() => dispatch({ type: 'navigate', screen: 'models' })}
          onNotify={showNotice}
          onOpenApprove={() => setActiveModal({ kind: 'approve' })}
          onOpenSigningDates={() => setActiveModal({ kind: 'signingDates' })}
          onOpenExport={() => setActiveModal({ kind: 'export' })}
          onOpenIntegration={(integrationKind) =>
            setActiveModal({ kind: 'integration', integrationKind })
          }
          onOpenDelivery={() => setActiveModal({ kind: 'delivery' })}
          onOpenReceiptHistory={(deliveryId) =>
            setActiveModal({ kind: 'receiptHist', deliveryId })
          }
          onGoLicenseSettings={() => dispatch({ type: 'navigate', screen: 'settings' })}
          onWorkingCopyAction={() => workingCopyMutation.mutate()}
          onIndexActe={() => indexActeMutation.mutate()}
        />

        <EditorFieldsRail
          detail={detail}
          variableTypes={meta.variable_types ?? []}
          leftTab={leftTab}
          editorMode={editorMode}
          isFrozen={isFrozen}
          shownOnMobile={mobileDrawer === 'fields'}
          varSearch={varSearch}
          liveVarValues={liveVarValues}
          tafqeetCache={tafqeetCache}
          busy={busy}
          varSearchInputRef={varSearchInputRef}
          onCloseMobileDrawer={() => setMobileDrawer(null)}
          onSwitchTab={setLeftTab}
          onVarSearchChange={setVarSearch}
          onVarLiveChange={(name, nextValue) =>
            setLiveVarValues((prev) => ({ ...prev, [name]: nextValue }))
          }
          onCommitVariable={(name, value, vtype) =>
            setVariableMutation.mutate({ name, value, vtype })
          }
          onOpenVarProperties={(variable) => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'varProps', variable });
          }}
          onInsertAmountLetters={(name) => {
            if (editorMode === 'markdown' && !isFrozen) {
              insertTokenInMarkdown(`[${name}|amount_words_with_digits]`, false);
            }
          }}
          onAddField={() => {
            setMobileDrawer(null);
            if (editorMode === 'markdown' && !isFrozen) {
              insertTokenInMarkdown('[اسم المتغير]', true);
            } else if (clauses.length > 0) {
              setActiveModal({ kind: 'insertVar' });
            }
          }}
          onDownloadWorkingCopy={() => workingCopyMutation.mutate()}
          onOpenSigningDates={() => {
            setMobileDrawer(null);
            setActiveModal({ kind: 'signingDates' });
          }}
          registerVarInputRef={(name, el) => {
            varInputRefs.current[name] = el;
          }}
        />
      </div>

      {/* All Editor Dialogs */}
      <ClauseDialog
        open={activeModal.kind === 'clause'}
        depotId={resolvedDepotId}
        mode={activeModal.kind === 'clause' ? activeModal.mode : 'add'}
        pos={activeModal.kind === 'clause' ? activeModal.pos : null}
        clause={activeModal.kind === 'clause' ? activeModal.clause : null}
        activeClausePos={activeClausePos}
        clausesLength={clauses.length}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <ClauseOptionsDialog
        open={activeModal.kind === 'clauseMenu'}
        depotId={resolvedDepotId}
        clause={activeModal.kind === 'clauseMenu' ? activeModal.clause : null}
        clausesLength={clauses.length}
        manualExcluded={detail.manual_excluded ?? []}
        onClose={() => setActiveModal({ kind: 'none' })}
        onEditClause={(clause) =>
          setActiveModal({ kind: 'clause', mode: 'edit', pos: clause.position, clause })
        }
        onOpenRule={(clause) => setActiveModal({ kind: 'clauseRule', clause })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <ClauseRuleDialog
        open={activeModal.kind === 'clauseRule'}
        depotId={resolvedDepotId}
        clause={activeModal.kind === 'clauseRule' ? activeModal.clause : null}
        detail={detail}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg)}
      />

      <InsertVariableDialog
        open={activeModal.kind === 'insertVar'}
        depotId={resolvedDepotId}
        clausePos={activeClausePos}
        clauses={clauses}
        existingVarNames={(detail.variables ?? []).map((v) => v.name)}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <VarPropertiesDialog
        open={activeModal.kind === 'varProps'}
        depotId={resolvedDepotId}
        variable={activeModal.kind === 'varProps' ? activeModal.variable : null}
        variableTypes={meta.variable_types ?? []}
        isFrozen={isFrozen}
        onClose={() => setActiveModal({ kind: 'none' })}
        onJumpToClause={handleGotoClause}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <GrammarDialog
        open={activeModal.kind === 'grammar'}
        depotId={resolvedDepotId}
        grammarRoles={meta.grammar_roles ?? []}
        clauses={clauses}
        activeClausePos={activeClausePos}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
        onNotify={(msg) => showNotice(msg, 'ok')}
      />

      <LinguistDialog
        open={activeModal.kind === 'linguist'}
        depotId={resolvedDepotId}
        isFrozen={isFrozen}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <PartiesDialog
        open={activeModal.kind === 'parties'}
        depotId={resolvedDepotId}
        detail={detail}
        isFrozen={isFrozen}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg)}
      />

      <DocxImportDialog
        open={activeModal.kind === 'docxImport'}
        depotId={resolvedDepotId}
        preview={activeModal.kind === 'docxImport' ? activeModal.preview : null}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <ClauseLibraryDialog
        open={activeModal.kind === 'clauseLib'}
        depotId={resolvedDepotId}
        isFrozen={isFrozen}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <SaveModelDialog
        open={activeModal.kind === 'saveModel'}
        depotId={resolvedDepotId}
        defaultTypeLabel={detail.type?.label_ar || ''}
        actTypes={meta.act_types ?? []}
        onClose={() => setActiveModal({ kind: 'none' })}
        onSaved={(msg) => showNotice(msg, 'ok')}
      />

      <BackupDialog
        open={activeModal.kind === 'backup'}
        selectedDepotId={resolvedDepotId}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <SigningDatesDialog
        open={activeModal.kind === 'signingDates'}
        depotId={resolvedDepotId}
        detail={detail}
        signingRules={meta.signing_rules ?? []}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg)}
      />

      <ApproveDialog
        open={activeModal.kind === 'approve'}
        depotId={resolvedDepotId}
        detail={detail}
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <ReasonDialog
        open={activeModal.kind === 'newRev'}
        depotId={resolvedDepotId}
        title="فتح مراجعة جديدة (-R)"
        label="سبب فتح الإصدار الجديد (مطلوب للتدقيق)"
        onClose={() => setActiveModal({ kind: 'none' })}
        onApplied={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <PreserveExternalWorkingCopyDialog
        open={activeModal.kind === 'preserveWc'}
        depotId={resolvedDepotId}
        onClose={() => setActiveModal({ kind: 'none' })}
        onPreserved={(res) => {
          announceWorkingCopySaved(res);
          const msg = res.file?.backup_path
            ? `تم الاحتفاظ بالتعديل الخارجي في: ${res.file.backup_path}`
            : undefined;
          void applyDetailView(res.view, msg);
        }}
      />

      <ExportDialog
        open={activeModal.kind === 'export'}
        depotId={resolvedDepotId}
        detail={detail}
        onClose={() => setActiveModal({ kind: 'none' })}
        onExported={(view, msg) => void applyDetailView(view, msg)}
      />

      <IntegrationDialog
        open={activeModal.kind === 'integration'}
        depotId={resolvedDepotId}
        kind={activeModal.kind === 'integration' ? activeModal.integrationKind : 'registration'}
        onClose={() => setActiveModal({ kind: 'none' })}
        onSaved={(view, msg) => void applyDetailView(view, msg)}
      />

      <DeliveryDialog
        open={activeModal.kind === 'delivery'}
        depotId={resolvedDepotId}
        onClose={() => setActiveModal({ kind: 'none' })}
        onSaved={(view, msg) => void applyDetailView(view, msg)}
      />

      <ReceiptHistoryDialog
        open={activeModal.kind === 'receiptHist'}
        depotId={resolvedDepotId}
        deliveryId={activeModal.kind === 'receiptHist' ? activeModal.deliveryId : null}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <SnapshotsDialog
        open={activeModal.kind === 'snapshots'}
        depotId={resolvedDepotId}
        detail={detail}
        isFrozen={isFrozen}
        onClose={() => setActiveModal({ kind: 'none' })}
        onOpenDiff={(fromRev) => setActiveModal({ kind: 'snapshotDiff', fromRev })}
        onRestored={(view, msg) => void applyDetailView(view, msg, { resetDirty: true })}
      />

      <SnapshotDiffDialog
        open={activeModal.kind === 'snapshotDiff'}
        depotId={resolvedDepotId}
        fromRev={activeModal.kind === 'snapshotDiff' ? activeModal.fromRev : null}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <RevisionsDialog
        open={activeModal.kind === 'revisions'}
        detail={detail}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <PreviewReportForDepotDialog
        open={activeModal.kind === 'previewReport'}
        depotId={resolvedDepotId}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <FollowupDialog
        open={activeModal.kind === 'followup'}
        depotId={resolvedDepotId}
        onClose={() => setActiveModal({ kind: 'none' })}
        onSaved={() => void applyDetailView(undefined, 'تم تسجيل المتابعة')}
      />

      <TimelineDialog
        open={activeModal.kind === 'timeline'}
        detail={detail}
        onClose={() => setActiveModal({ kind: 'none' })}
      />

      <AuthoringHelpDialog
        open={activeModal.kind === 'help'}
        onClose={() => setActiveModal({ kind: 'none' })}
      />
    </div>
  );
}
