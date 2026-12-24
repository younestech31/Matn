import { useState } from 'react';
import type { CeClause, CeDepotDetailResponse } from '../../api/ceTypes';
import {
  CheckCircleIcon,
  ClockIcon,
  CloseIcon,
  CodeIcon,
  CopyIcon,
  DateIcon,
  EyeIcon,
  FolderIcon,
  GridIcon,
  HelpIcon,
  LinkIcon,
  ListCheckIcon,
  ListIcon,
  MoreIcon,
  PenIcon,
  PlusIcon,
  SaveIcon,
  ScalesIcon,
  UploadIcon,
  UsersIcon,
} from '../../components/Icons';

interface EditorOutlineRailProps {
  detail: CeDepotDetailResponse;
  isFrozen: boolean;
  activeClausePos: number;
  shownOnMobile: boolean;
  busy: boolean;
  onCloseMobileDrawer: () => void;
  onGotoClause: (pos: number) => void;
  onEditClause: (pos: number, clause: CeClause) => void;
  onOpenClauseMenu: (pos: number, clause: CeClause) => void;
  onMoveClause: (fromPos: number, toPos: number) => void;
  onAddClause: () => void;
  onSwitchMode: (mode: 'paper' | 'markdown' | 'lifecycle') => void;
  onOpenParties: () => void;
  onOpenGrammar: () => void;
  onOpenLinguist: () => void;
  onOpenDocxImport: () => void;
  onOpenClauseLibrary: () => void;
  onOpenSaveModel: () => void;
  onGoModels: () => void;
  onOpenBackup: () => void;
  onOpenSigningDates: () => void;
  onOpenSnapshots: () => void;
  onOpenRevisions: () => void;
  onOpenPreviewReport: () => void;
  onOpenFollowup: () => void;
  onOpenTimeline: () => void;
  onGoReception: () => void;
  onOpenHelp: () => void;
}

export function EditorOutlineRail({
  detail,
  isFrozen,
  activeClausePos,
  shownOnMobile,
  busy,
  onCloseMobileDrawer,
  onGotoClause,
  onEditClause,
  onOpenClauseMenu,
  onMoveClause,
  onAddClause,
  onSwitchMode,
  onOpenParties,
  onOpenGrammar,
  onOpenLinguist,
  onOpenDocxImport,
  onOpenClauseLibrary,
  onOpenSaveModel,
  onGoModels,
  onOpenBackup,
  onOpenSigningDates,
  onOpenSnapshots,
  onOpenRevisions,
  onOpenPreviewReport,
  onOpenFollowup,
  onOpenTimeline,
  onGoReception,
  onOpenHelp,
}: EditorOutlineRailProps) {
  const [dragFromPos, setDragFromPos] = useState<number | null>(null);
  const [dragOverPos, setDragOverPos] = useState<number | null>(null);

  const draft = detail.draft ?? null;
  const clauses = detail.clauses ?? [];
  const excluded = new Set(detail.excluded ?? []);
  const clauseRules = detail.clause_rules ?? {};
  const ruleHidden = new Set(detail.rule_hidden ?? []);
  const signingCount = (detail.signing?.dates ?? detail.signing_dates ?? []).length;
  const canEdit = Boolean(draft && !isFrozen);

  return (
    <aside
      id="outline"
      className={`rail right${shownOnMobile ? ' shown' : ''}`}
      aria-label="لوحة بنود العقد"
    >
      <div className="railTitle">
        <div className="titleline">
          <strong>فهرس البنود</strong>
          <b className="number">{clauses.length}</b>
        </div>
        <button
          className="iconbtn rail-x"
          type="button"
          onClick={onCloseMobileDrawer}
          aria-label="إغلاق لوحة البنود"
        >
          <CloseIcon size={16} />
        </button>
      </div>

      <div className="outline-scroll">
        <nav id="toc" aria-label="التنقل بين البنود">
          {clauses.length > 0 ? (
            clauses.map((clause) => {
              const hasRule = Boolean(clauseRules[String(clause.position)]?.var);
              const isHidden = excluded.has(clause.position);
              const isActive = activeClausePos === clause.position;
              const isDragging = dragFromPos === clause.position;
              const isDragOver = dragOverPos === clause.position && dragFromPos !== clause.position;

              const rowClass = [
                'tocrow',
                isActive ? 'active' : '',
                hasRule ? 'conditional' : '',
                isHidden ? 'cond-hidden' : '',
                isDragging ? 'dragging' : '',
                isDragOver ? 'drag-over' : '',
              ]
                .filter(Boolean)
                .join(' ');

              return (
                <div
                  key={clause.position}
                  className={rowClass}
                  draggable={canEdit && !busy}
                  data-drag-pos={clause.position}
                  onDragStart={() => setDragFromPos(clause.position)}
                  onDragEnd={() => {
                    setDragFromPos(null);
                    setDragOverPos(null);
                  }}
                  onDragOver={(event) => {
                    if (!canEdit) return;
                    event.preventDefault();
                    setDragOverPos(clause.position);
                  }}
                  onDragLeave={() => {
                    if (dragOverPos === clause.position) setDragOverPos(null);
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    setDragOverPos(null);
                    if (dragFromPos != null && dragFromPos !== clause.position) {
                      onMoveClause(dragFromPos, clause.position);
                    }
                    setDragFromPos(null);
                  }}
                >
                  <button
                    className="goto"
                    type="button"
                    data-goto-clause={clause.position}
                    title={`${clause.title}${ruleHidden.has(clause.position) ? ' (مخفي بالشرط)' : ''}`}
                    onClick={() => onGotoClause(clause.position)}
                  >
                    <span className="num">{clause.position + 1}</span>
                    <span className="toc-title">{clause.title || 'بند بدون عنوان'}</span>
                  </button>
                  {canEdit ? (
                    <>
                      <button
                        className="clause-mini-btn"
                        type="button"
                        data-edit-clause={clause.position}
                        title="تحرير البند"
                        aria-label={`تحرير البند ${clause.position + 1}`}
                        onClick={() => onEditClause(clause.position, clause)}
                      >
                        <PenIcon size={13} />
                      </button>
                      <button
                        className="clause-mini-btn"
                        type="button"
                        data-clause-menu={clause.position}
                        title="خيارات البند"
                        aria-label={`خيارات البند ${clause.position + 1}`}
                        onClick={() => onOpenClauseMenu(clause.position, clause)}
                      >
                        <MoreIcon size={14} />
                      </button>
                    </>
                  ) : null}
                </div>
              );
            })
          ) : (
            <div className="muted" style={{ padding: '10px 6px', fontSize: 13 }}>
              {draft ? (
                <>
                  أضف بندًا جديدًا أو استخدم <code># اسم البند</code>.
                </>
              ) : (
                'لا توجد مسوّدة بعد.'
              )}
            </div>
          )}
        </nav>

        {canEdit ? (
          <button
            className="addSect"
            type="button"
            id="btnAddClause"
            onClick={onAddClause}
            disabled={busy}
          >
            <PlusIcon size={16} />
            <span>إضافة بند</span>
          </button>
        ) : null}

        <div className="toolgroup">
          <div className="sectionlabel">أدوات المستند</div>
          {draft ? (
            <button type="button" id="toolSource" onClick={() => onSwitchMode('markdown')}>
              <CodeIcon size={17} />
              <span>المصدر النصّي</span>
            </button>
          ) : null}
          <button type="button" id="toolParties" onClick={onOpenParties}>
            <UsersIcon size={17} />
            <span>سجل الأطراف</span>
          </button>
          <button type="button" id="toolGrammar" onClick={onOpenGrammar}>
            <ScalesIcon size={17} />
            <span>صياغة قانونية وتفقيط</span>
          </button>
          {draft ? (
            <button type="button" id="toolLinguist" onClick={onOpenLinguist}>
              <CheckCircleIcon size={17} />
              <span>المساعد اللغوي المحلي</span>
            </button>
          ) : null}
          {canEdit ? (
            <>
              <button type="button" id="toolImportDocx" onClick={onOpenDocxImport}>
                <UploadIcon size={17} />
                <span>استيراد Word</span>
              </button>
              <button type="button" id="toolClauseLib" onClick={onOpenClauseLibrary}>
                <ListIcon size={17} />
                <span>مكتبة البنود</span>
              </button>
            </>
          ) : null}
          {draft ? (
            <button type="button" id="toolSaveModel" onClick={onOpenSaveModel}>
              <ListIcon size={17} />
              <span>حفظ كنموذج عقد</span>
            </button>
          ) : null}
          <button type="button" id="toolGoModels" onClick={onGoModels}>
            <GridIcon size={17} />
            <span>إدارة نماذج العقود</span>
          </button>
          <button type="button" id="toolBackup" onClick={onOpenBackup}>
            <SaveIcon size={17} />
            <span>النسخ الاحتياطي والتدقيق</span>
          </button>
        </div>

        <div className="toolgroup">
          <div className="sectionlabel">سير العمل والاعتماد</div>
          <button type="button" id="toolSigningDates" onClick={onOpenSigningDates}>
            <DateIcon size={17} />
            <span>تواريخ الإمضاء المرتبة ({signingCount})</span>
          </button>
          <button type="button" id="toolLifecycle" onClick={() => onSwitchMode('lifecycle')}>
            <ListCheckIcon size={17} />
            <span>مراحل الملف والبوابات</span>
          </button>
          <button type="button" id="toolSnapshots" onClick={onOpenSnapshots}>
            <ClockIcon size={17} />
            <span>سجل اللقطات والمقارنة</span>
          </button>
          <button type="button" id="toolRevisions" onClick={onOpenRevisions}>
            <CopyIcon size={17} />
            <span>الإصدارات والاعتمادات</span>
          </button>
          <button type="button" id="toolPreviewReport" onClick={onOpenPreviewReport}>
            <EyeIcon size={17} />
            <span>فحص قالب Word الفعلي</span>
          </button>
          <button type="button" id="toolFollowup" onClick={onOpenFollowup}>
            <DateIcon size={17} />
            <span>سجل المتابعة والنواقص</span>
          </button>
          <button type="button" id="toolTimeline" onClick={onOpenTimeline}>
            <LinkIcon size={17} />
            <span>المسار الزمني</span>
          </button>
        </div>
      </div>

      <div className="railFoot">
        <button className="btn outline small" type="button" id="railBackReception" onClick={onGoReception}>
          <FolderIcon size={15} />
          <span>الاستقبال</span>
        </button>
        <button
          className="iconbtn help"
          type="button"
          id="railHelpBtn"
          title="قواعد الصياغة"
          aria-label="قواعد الصياغة"
          onClick={onOpenHelp}
        >
          <HelpIcon size={18} />
        </button>
      </div>
    </aside>
  );
}
