import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import type {
  CeClause,
  CeClauseAlign,
  CeClauseSegment,
  CeDepotDetailResponse,
} from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import {
  AlignIcon,
  BoldIcon,
  BracesIcon,
  ChevronDownIcon,
  DocIcon,
  FolderIcon,
  ListIcon,
  MinusIcon,
  PenIcon,
  PlusIcon,
  UndoIcon,
} from '../../components/Icons';
import { EditorLifecyclePanel } from './EditorLifecyclePanel';

export interface TafqeetCacheEntry {
  status: 'loading' | 'ready' | 'error';
  text?: string;
  normalized?: string;
  error?: string;
}

export interface MdSelectionRange {
  start: number;
  end: number;
}

interface EditorPaperWorkspaceProps {
  detail: CeDepotDetailResponse;
  editorMode: 'paper' | 'markdown' | 'lifecycle';
  isFrozen: boolean;
  zoom: number;
  activeClausePos: number;
  draftMd: string;
  liveVarValues: Record<string, string>;
  tafqeetCache: Record<string, TafqeetCacheEntry>;
  busy: boolean;
  mdEditorRef: MutableRefObject<HTMLTextAreaElement | null>;
  mdSelectionRef: MutableRefObject<MdSelectionRange>;
  onZoomChange: (nextZoom: number) => void;
  onDraftMdChange: (nextMd: string) => void;
  onSwitchMode: (mode: 'paper' | 'markdown' | 'lifecycle') => void;
  onStartFromModele: (modeleId: number) => void;
  onStartBlank: () => void;
  onUndoSnapshot: (revision: number) => void;
  onToolbarBold: () => void;
  onCycleAlign: () => void;
  onToolbarInsertVar: () => void;
  onToolbarInsertClause: () => void;
  onEditClause: (pos: number, clause: CeClause) => void;
  onChipClick: (varName: string) => void;
  onOpenNewRevision: () => void;
  onGoModels: () => void;
  onNotify: (msg: string, kind?: 'ok' | 'error') => void;
  onOpenApprove: () => void;
  onOpenSigningDates: () => void;
  onOpenExport: () => void;
  onOpenIntegration: (kind: 'registration' | 'publication') => void;
  onOpenDelivery: () => void;
  onOpenReceiptHistory: (deliveryId: number) => void;
  onGoLicenseSettings: () => void;
  onWorkingCopyAction: () => void;
  onIndexActe: () => void;
}

function ClauseBodySegments({
  clause,
  liveVarValues,
  tafqeetCache,
  onChipClick,
}: {
  clause: CeClause;
  liveVarValues: Record<string, string>;
  tafqeetCache: Record<string, TafqeetCacheEntry>;
  onChipClick: (varName: string) => void;
}) {
  const segments = clause.segments;
  if (!segments) {
    return <>{clause.body || ''}</>;
  }

  return (
    <>
      {segments.map((seg: CeClauseSegment, idx: number) => {
        if (seg.type === 'strong') {
          return <strong key={idx}>{seg.text}</strong>;
        }
        if (seg.type === 'ref') {
          return (
            <span key={idx} className="chip refchip">
              {seg.text}
            </span>
          );
        }
        if (seg.type === 'variable') {
          const name = seg.name || '';
          const rawName = seg.raw || name;
          const liveRaw = name in liveVarValues ? liveVarValues[name] : seg.value;
          const val = String(liveRaw ?? '').trim();
          const cls = val ? 'chip' : 'chip blank';
          const filterKind = seg.tafqeet_kind || '';

          let displayText = val || rawName;
          if (filterKind && val) {
            const key = `${filterKind}:${val}`;
            const entry = tafqeetCache[key];
            if (!entry || entry.status === 'loading') {
              displayText = 'جارٍ التفقيط…';
            } else if (entry.status === 'ready') {
              displayText = entry.text || val;
            } else {
              displayText = filterKind === 'amount' ? 'مبلغ غير صالح' : 'قيمة غير صالحة';
            }
          }

          return (
            <button
              key={idx}
              type="button"
              className={cls}
              data-chip-var={name}
              data-amount-chip={filterKind ? name : undefined}
              data-amount-filter={filterKind ? rawName : undefined}
              data-tafqeet-kind={filterKind || undefined}
              title={rawName}
              onClick={() => onChipClick(name)}
            >
              {displayText}
            </button>
          );
        }
        return <span key={idx}>{seg.text || ''}</span>;
      })}
    </>
  );
}

export function EditorPaperWorkspace({
  detail,
  editorMode,
  isFrozen,
  zoom,
  activeClausePos,
  draftMd,
  liveVarValues,
  tafqeetCache,
  busy,
  mdEditorRef,
  mdSelectionRef,
  onZoomChange,
  onDraftMdChange,
  onSwitchMode,
  onStartFromModele,
  onStartBlank,
  onUndoSnapshot,
  onToolbarBold,
  onCycleAlign,
  onToolbarInsertVar,
  onToolbarInsertClause,
  onEditClause,
  onChipClick,
  onOpenNewRevision,
  onGoModels,
  onNotify,
  onOpenApprove,
  onOpenSigningDates,
  onOpenExport,
  onOpenIntegration,
  onOpenDelivery,
  onOpenReceiptHistory,
  onGoLicenseSettings,
  onWorkingCopyAction,
  onIndexActe,
}: EditorPaperWorkspaceProps) {
  const api = useCeApi();
  const [livePreviewText, setLivePreviewText] = useState<string>('جارٍ إعداد المعاينة…');
  const previewSeqRef = useRef(0);

  const depot = detail.depot;
  const acte = detail.acte ?? null;
  const draft = detail.draft ?? null;
  const clauses = detail.clauses ?? [];
  const vars = detail.variables ?? [];
  const excluded = new Set(detail.excluded ?? []);
  const clauseMeta = detail.clause_meta ?? {};
  const readiness = detail.readiness ?? null;
  const snapshots = detail.snapshots ?? [];
  const activeAlign: CeClauseAlign = clauseMeta[String(activeClausePos)]?.align || 'right';

  const valuesKey = JSON.stringify(liveVarValues);

  useEffect(() => {
    if (editorMode !== 'markdown' || !draft) return;
    const seq = ++previewSeqRef.current;
    setLivePreviewText('جارٍ إعداد المعاينة…');
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.previewDraftText({
          depot_id: depot.id,
          markdown: draftMd,
          values: liveVarValues,
        });
        if (seq === previewSeqRef.current) {
          setLivePreviewText(res.text || 'لا توجد بنود للمعاينة.');
        }
      } catch (err) {
        if (seq === previewSeqRef.current) {
          setLivePreviewText(`تعذرت المعاينة: ${getErrorMessage(err, 'خطأ غير متوقع')}`);
        }
      }
    }, 300);
    return () => window.clearTimeout(timer);
    // valuesKey serializes liveVarValues safely for dependency tracking
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, depot.id, draft?.id, editorMode, draftMd, valuesKey]);

  const captureMdSelection = () => {
    const el = mdEditorRef.current;
    if (!el) return;
    mdSelectionRef.current = {
      start: el.selectionStart ?? el.value.length,
      end: el.selectionEnd ?? el.value.length,
    };
  };

  const refBadge = acte
    ? `فهرس: ${acte.repertoire}`
    : `إيداع #${depot.ref_no}/${depot.year ?? ''} (قبل الفهرسة)`;

  const missingLabels = detail.requiredMissingLabels ?? [];
  const dc = detail.docs_completeness;

  return (
    <main className="workspace">
      <div className="toolbar">
        <div className="toolset">
          {draft && !isFrozen ? (
            <>
              <button
                className="iconbtn"
                type="button"
                id="tbUndo"
                title="تراجع (استعادة اللقطة السابقة)"
                aria-label="تراجع (استعادة اللقطة السابقة)"
                disabled={busy || snapshots.length < 2}
                onClick={() => {
                  if (snapshots.length >= 2) {
                    onUndoSnapshot(snapshots[1].revision);
                  }
                }}
              >
                <UndoIcon size={16} />
              </button>
              <span className="divider" />
              <button
                className="iconbtn"
                type="button"
                id="tbBold"
                title="نص عريض (**...**)"
                aria-label="نص عريض"
                disabled={busy}
                onClick={onToolbarBold}
              >
                <BoldIcon size={16} />
              </button>
              <button
                className="iconbtn matn-editor-align-btn"
                type="button"
                id="tbAlign"
                title="محاذاة البند النشط"
                aria-label="محاذاة البند النشط"
                disabled={busy || clauses.length === 0}
                onClick={onCycleAlign}
              >
                <AlignIcon align={activeAlign} size={16} />
                <ChevronDownIcon size={11} />
              </button>
              <span className="divider" />
              <button
                className="chipbtn"
                type="button"
                id="btnInsertVar"
                disabled={busy}
                onClick={onToolbarInsertVar}
              >
                <BracesIcon size={15} />
                <span>إدراج حقل</span>
              </button>
              {editorMode === 'markdown' ? (
                <button
                  className="chipbtn"
                  type="button"
                  id="btnInsertClause"
                  disabled={busy}
                  onClick={onToolbarInsertClause}
                >
                  <PlusIcon size={15} />
                  <span># بند</span>
                </button>
              ) : null}
            </>
          ) : (
            <span className="muted" style={{ fontSize: 13 }}>
              {detail.type?.label_ar || 'ملف عقد'}
            </span>
          )}
        </div>

        <div className="toolset zoomset" dir="ltr">
          <button
            className="iconbtn"
            type="button"
            id="zOut"
            title="تصغير"
            aria-label="تصغير"
            onClick={() => onZoomChange(Math.max(0.75, Number((zoom - 0.1).toFixed(2))))}
          >
            <MinusIcon size={15} />
          </button>
          <button
            type="button"
            id="zReset"
            title="إعادة الحجم"
            onClick={() => onZoomChange(1)}
          >
            {Math.round(zoom * 100)}%
          </button>
          <button
            className="iconbtn"
            type="button"
            id="zIn"
            title="تكبير"
            aria-label="تكبير"
            onClick={() => onZoomChange(Math.min(1.4, Number((zoom + 0.1).toFixed(2))))}
          >
            <PlusIcon size={15} />
          </button>
        </div>
      </div>

      <div id="paperScroll">
        <div className="paperpad">
          {editorMode === 'lifecycle' ? (
            <EditorLifecyclePanel
              detail={detail}
              isFrozen={isFrozen}
              busy={busy}
              onNotify={onNotify}
              onOpenApprove={onOpenApprove}
              onOpenSigningDates={onOpenSigningDates}
              onOpenExport={onOpenExport}
              onOpenIntegration={onOpenIntegration}
              onOpenDelivery={onOpenDelivery}
              onOpenReceiptHistory={onOpenReceiptHistory}
              onGoLicenseSettings={onGoLicenseSettings}
              onWorkingCopyAction={onWorkingCopyAction}
              onIndexActe={onIndexActe}
            />
          ) : !draft ? (
            <div className="paper matn-editor-paper-empty" style={{ zoom }}>
              <div className="paperTitle">بدء صياغة المسوّدة</div>
              <div className="ornament">◆</div>
              <p className="explain" style={{ textAlign: 'center' }}>
                الملف <strong>#{depot.ref_no}</strong> ({depot.party1}
                {depot.party2 ? ` × ${depot.party2}` : ''}). اختر <strong>نموذج عقد</strong> جاهز أو
                ابدأ مسوّدة فارغة مباشرة بصيغة <code># بند</code> و<code>[اسم المتغير]</code> — لا
                تُشترط الفهرسة المسبقة للتحرير.
              </p>
              {missingLabels.length > 0 ? (
                <div className="notice" style={{ marginTop: 14 }}>
                  حالة الوثائق: <strong>{dc?.label || 'لا توجد وثائق مرفقة'}</strong> —{' '}
                  {dc?.docs_enforced
                    ? 'إرفاق الوثائق الإلزامية مطلوب قبل الفهرسة، ولا يمنع بدء التحرير الآن.'
                    : 'رفع الوثائق اختياري، ويمكنك بدء التحرير فورًا وإضافة المرفقات في أي وقت.'}
                </div>
              ) : null}
              <div className="cardgrid" style={{ marginTop: 18 }}>
                {(detail.modeles ?? []).map((m) => (
                  <button
                    key={m.id}
                    className="tpl"
                    type="button"
                    data-start-modele={m.id}
                    disabled={busy}
                    onClick={() => onStartFromModele(m.id)}
                  >
                    <span className="badgeIcon">
                      <DocIcon size={19} />
                    </span>
                    <span>
                      <strong>{m.label}</strong>
                      <small>
                        {m.type_label || 'نموذج عقد'} · {m.clause_count || 0} بند ·{' '}
                        {m.variable_count || 0} متغير
                      </small>
                    </span>
                  </button>
                ))}
                <button
                  className="tpl"
                  type="button"
                  data-start-blank="1"
                  disabled={busy}
                  onClick={onStartBlank}
                >
                  <span className="badgeIcon">
                    <PlusIcon size={19} />
                  </span>
                  <span>
                    <strong>مسوّدة جديدة فارغة</strong>
                    <small>ابدأ كتابة البنود والمتغيرات مباشرة</small>
                  </span>
                </button>
              </div>
              <div
                className="inline"
                style={{ gap: 8, justifyContent: 'center', marginTop: 14, flexWrap: 'wrap' }}
              >
                <button
                  className="btn outline small"
                  type="button"
                  id="goModelsFromStart"
                  onClick={onGoModels}
                >
                  <ListIcon size={14} />
                  <span>إدارة نماذج العقود</span>
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  id="goLifecycleFromPaper"
                  onClick={() => onSwitchMode('lifecycle')}
                >
                  <FolderIcon size={14} />
                  <span>إدارة الوثائق والمراحل</span>
                </button>
              </div>
            </div>
          ) : editorMode === 'markdown' ? (
            <div className="paper" style={{ zoom }}>
              {isFrozen ? (
                <div className="ce-frozen-banner">
                  <span>
                    <strong>المسوّدة مقفولة بعد الاعتماد</strong> (الإصدار R{draft.revision_no}) —
                    لا يُسمح بتعديلها إلا بفتح إصدار جديد بسبب مكتوب.
                  </span>
                  <button
                    className="btn outline small"
                    type="button"
                    id="bannerNewRev"
                    onClick={onOpenNewRevision}
                  >
                    فتح مراجعة جديدة
                  </button>
                </div>
              ) : null}
              <div className="paper-head">
                <span className="docmark">تحرير المصدر النصّي (Markdown × المحرك)</span>
                <span className="ref">
                  {refBadge} · R{draft.revision_no || 1}
                </span>
              </div>
              <p className="muted" style={{ margin: '10px 0 12px' }}>
                استخدم <code># عنوان البند</code> لفتح بند جديد و<code>[اسم المتغير]</code> لإدراج
                حقل تفاعلي موحّد.
              </p>
              <textarea
                ref={mdEditorRef}
                className="ce-md-area"
                id="mdEditor"
                aria-label="محرر النص المصدري للعقد"
                value={draftMd}
                readOnly={isFrozen}
                onChange={(event) => {
                  mdSelectionRef.current = {
                    start: event.target.selectionStart ?? event.target.value.length,
                    end: event.target.selectionEnd ?? event.target.value.length,
                  };
                  onDraftMdChange(event.target.value);
                }}
                onSelect={captureMdSelection}
                onClick={captureMdSelection}
                onKeyUp={captureMdSelection}
                onBlur={captureMdSelection}
              />
              <section className="notice" style={{ marginTop: 14 }}>
                <strong>معاينة نص البنود المباشرة</strong>
                <p className="muted">
                  تظهر القيم والحروف هنا أثناء التحرير، دون تغيير النص الأصلي أو حفظ قيمة منفصلة.
                  التنسيق النهائي في نسخة Word.
                </p>
                <div id="mdLivePreview" className="matn-editor-live-preview" aria-live="polite">
                  {livePreviewText}
                </div>
              </section>
              {(detail.warnings ?? []).length > 0 ? (
                <div className="notice warm matn-editor-warnings">
                  {(detail.warnings ?? []).map((w, idx) => (
                    <div key={idx}>• {w}</div>
                  ))}
                </div>
              ) : null}
            </div>
          ) : (
            <article id="paper" className="paper" style={{ zoom }} aria-label="ورقة العقد">
              {isFrozen ? (
                <div className="ce-frozen-banner">
                  <span>
                    <strong>نسخة معتمدة ومجمّدة</strong> — رقم الإشهاد:{' '}
                    <bdi dir="ltr">{String(detail.attestation?.number ?? '')}</bdi>
                    {depot.is_indexed ? '' : ' · بانتظار الفهرسة'}
                  </span>
                  <button
                    className="btn outline small"
                    type="button"
                    id="bannerNewRev"
                    onClick={onOpenNewRevision}
                  >
                    فتح مراجعة جديدة
                  </button>
                </div>
              ) : null}
              <div className="paper-head">
                <span className="docmark">{detail.type?.label_ar || 'عقد موثق'}</span>
                <span className="ref">
                  {refBadge} · R{draft.revision_no || 1}
                </span>
              </div>
              <h1 className="paperTitle">{detail.type?.label_ar || 'مسودة عقد'}</h1>
              <div className="ornament">◆</div>
              {clauses.length > 0 ? (
                clauses.map((clause) => {
                  const align = clauseMeta[String(clause.position)]?.align || 'right';
                  const isActive = activeClausePos === clause.position;
                  const isExcluded = excluded.has(clause.position);
                  return (
                    <section
                      key={clause.position}
                      className={`clause${isActive ? ' active' : ''}${isExcluded ? ' excluded' : ''}`}
                      id={`clause-${clause.position}`}
                    >
                      <div className="heading">
                        <span className="prefix">البند {clause.position + 1}</span>
                        <span className="punct">—</span>
                        <span className="hText">{clause.title}</span>
                        {!isFrozen ? (
                          <button
                            className="clause-mini-btn"
                            type="button"
                            data-edit-clause={clause.position}
                            title="تحرير البند"
                            aria-label={`تحرير البند ${clause.position + 1}`}
                            style={{ opacity: 0.6 }}
                            onClick={() => onEditClause(clause.position, clause)}
                          >
                            <PenIcon size={13} />
                          </button>
                        ) : null}
                      </div>
                      <div
                        className={`bodyText${!isFrozen ? ' clause-body-editable' : ''}`}
                        style={{ textAlign: align }}
                      >
                        <ClauseBodySegments
                          clause={clause}
                          liveVarValues={liveVarValues}
                          tafqeetCache={tafqeetCache}
                          onChipClick={onChipClick}
                        />
                      </div>
                    </section>
                  );
                })
              ) : (
                <div className="ce-empty">
                  لا توجد بنود بعد. استخدم زر «+ إضافة بند» أو انتقل إلى «تحرير النص».
                </div>
              )}
              <div className="tail">
                {detail.attestation ? (
                  <>
                    مُعتمد ببصمة SHA-256:{' '}
                    <bdi dir="ltr">{String(detail.attestation.docx_sha || '').slice(0, 20)}…</bdi>
                  </>
                ) : (
                  'الديباجة والإطار والخاتمة الرسمية تُضاف حرفيًا من قالب Word المعتمد في محرك Python.'
                )}
              </div>
            </article>
          )}
        </div>
      </div>

      <footer className="docfoot">
        <div>
          <b>{clauses.length} بنود</b>
          <span>•</span>
          <b>{vars.length} متغيرات فريدة</b>
          {readiness?.headline ? (
            <>
              <span>•</span>
              <b>{readiness.headline}</b>
            </>
          ) : null}
        </div>
        <div>
          <span>{draft ? `R${draft.revision_no || 1}` : 'دون مسوّدة'}</span>
          <span>•</span>
          <span>محرك Python</span>
        </div>
      </footer>
    </main>
  );
}
