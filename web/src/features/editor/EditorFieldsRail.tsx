import type { RefObject } from 'react';
import type {
  CeDepotDetailResponse,
  CeKeyLabelItem,
  CeVariable,
} from '../../api/ceTypes';
import {
  CheckCircleIcon,
  CloseIcon,
  DateIcon,
  PlusIcon,
  SearchIcon,
  SettingsIcon,
  WarnIcon,
} from '../../components/Icons';
import type { TafqeetCacheEntry } from './EditorPaperWorkspace';

interface EditorFieldsRailProps {
  detail: CeDepotDetailResponse;
  variableTypes: CeKeyLabelItem[];
  leftTab: 'vars' | 'audit';
  editorMode: 'paper' | 'markdown' | 'lifecycle';
  isFrozen: boolean;
  shownOnMobile: boolean;
  varSearch: string;
  liveVarValues: Record<string, string>;
  tafqeetCache: Record<string, TafqeetCacheEntry>;
  busy: boolean;
  varSearchInputRef: RefObject<HTMLInputElement>;
  onCloseMobileDrawer: () => void;
  onSwitchTab: (tab: 'vars' | 'audit') => void;
  onVarSearchChange: (q: string) => void;
  onVarLiveChange: (name: string, nextValue: string) => void;
  onCommitVariable: (name: string, value: string, vtype?: string) => void;
  onOpenVarProperties: (variable: CeVariable) => void;
  onInsertAmountLetters: (name: string) => void;
  onAddField: () => void;
  onDownloadWorkingCopy: () => void;
  onOpenSigningDates: () => void;
  registerVarInputRef: (name: string, el: HTMLInputElement | null) => void;
}

export function EditorFieldsRail({
  detail,
  variableTypes,
  leftTab,
  editorMode,
  isFrozen,
  shownOnMobile,
  varSearch,
  liveVarValues,
  tafqeetCache,
  busy,
  varSearchInputRef,
  onCloseMobileDrawer,
  onSwitchTab,
  onVarSearchChange,
  onVarLiveChange,
  onCommitVariable,
  onOpenVarProperties,
  onInsertAmountLetters,
  onAddField,
  onDownloadWorkingCopy,
  onOpenSigningDates,
  registerVarInputRef,
}: EditorFieldsRailProps) {
  const depot = detail.depot;
  const draft = detail.draft ?? null;
  const vars = detail.variables ?? [];
  const readiness = detail.readiness ?? null;
  const wc = detail.working_copy ?? {};
  const signing = detail.signing ?? {};
  const signingCount = (signing.dates ?? detail.signing_dates ?? []).length;
  const readinessBlocking = readiness?.blocking ?? [];
  const readinessWarnings = readiness?.warnings ?? [];
  const blockingCount = readinessBlocking.length;

  const normalizedQuery = varSearch.trim().toLowerCase();
  const filteredVars = normalizedQuery
    ? vars.filter(
        (v) =>
          v.name.toLowerCase().includes(normalizedQuery) ||
          (liveVarValues[v.name] ?? v.value ?? '').toLowerCase().includes(normalizedQuery),
      )
    : vars;

  const filledCount = vars.filter(
    (v) => String(liveVarValues[v.name] ?? v.value ?? '').trim().length > 0,
  ).length;
  const pct = vars.length > 0 ? Math.round((filledCount / vars.length) * 100) : 100;
  const validationErrors = detail.validation?.errors ?? [];
  const partyBindings = detail.party_bindings ?? {};

  return (
    <aside
      id="fields"
      className={`rail left${shownOnMobile ? ' shown' : ''}`}
      aria-label="بيانات العقد"
    >
      <div className="railTitle">
        <div className="titleline">
          <strong>المتغيرات والتدقيق</strong>
        </div>
        <div className="inline" style={{ gap: 6 }}>
          {draft && !isFrozen ? (
            <button
              className="small-add"
              type="button"
              id="btnAddField"
              title="إضافة متغير جديد للبند"
              disabled={busy}
              onClick={onAddField}
            >
              <PlusIcon size={15} />
              <span>حقل</span>
            </button>
          ) : null}
          <button
            className="iconbtn rail-x"
            type="button"
            onClick={onCloseMobileDrawer}
            aria-label="إغلاق لوحة المتغيرات"
          >
            <CloseIcon size={16} />
          </button>
        </div>
      </div>

      <div className="tabs">
        <button
          type="button"
          className={leftTab === 'vars' ? 'on' : undefined}
          data-ltab="vars"
          onClick={() => onSwitchTab('vars')}
        >
          <span>الحقول</span>
          <b className="number">{vars.length}</b>
        </button>
        <button
          type="button"
          className={leftTab === 'audit' ? 'on' : undefined}
          data-ltab="audit"
          onClick={() => onSwitchTab('audit')}
        >
          <span>الجاهزية</span>
          <b id="auditBadge" className={blockingCount ? 'warn' : undefined}>
            {blockingCount || '✓'}
          </b>
        </button>
      </div>

      {leftTab === 'vars' ? (
        <>
          <div id="fieldSearchBar">
            <label className="search">
              <SearchIcon size={16} />
              <input
                ref={varSearchInputRef}
                id="varSearchInput"
                placeholder="بحث في المتغيرات…"
                aria-label="بحث في المتغيرات"
                value={varSearch}
                onChange={(event) => onVarSearchChange(event.target.value)}
              />
            </label>
          </div>

          <div className="field-scroll">
            {filteredVars.length > 0 ? (
              filteredVars.map((variable) => {
                const currentValue =
                  variable.name in liveVarValues
                    ? liveVarValues[variable.name]
                    : (variable.value ?? '');
                const trimmed = currentValue.trim();
                const isEmpty = trimmed.length === 0;
                const validationErr = validationErrors.find(
                  (e) => e.name === variable.name && e.reason !== 'empty',
                );
                const isBound = Boolean(partyBindings[variable.name]);

                const amountEntry =
                  variable.vtype === 'amount' && trimmed
                    ? tafqeetCache[`amount:${trimmed}`]
                    : undefined;
                const areaEntry =
                  variable.vtype === 'area' && trimmed
                    ? tafqeetCache[`area:${trimmed}`]
                    : undefined;

                return (
                  <div className="fieldrow" key={variable.name}>
                    <div className="field-label">
                      <label title={variable.name} htmlFor={`var-in-${variable.name}`}>
                        {variable.name}
                        {isBound ? (
                          <span className="clause-rule-dot" title="مرتبط بسجل الأطراف">
                            {' '}
                            ●
                          </span>
                        ) : null}
                      </label>
                      <div className="field-actions">
                        <button
                          type="button"
                          className={`countLink${isEmpty ? ' zero' : ''}`}
                          data-var-props={variable.name}
                          title="مواضع الظهور"
                          onClick={() => onOpenVarProperties(variable)}
                        >
                          ×{variable.occurrences}
                        </button>
                        <button
                          type="button"
                          className="iconbtn fieldEdit"
                          data-var-props={variable.name}
                          title="خصائص المتغير"
                          aria-label={`خصائص المتغير ${variable.name}`}
                          onClick={() => onOpenVarProperties(variable)}
                        >
                          <SettingsIcon size={14} />
                        </button>
                      </div>
                    </div>

                    <div className="matn-editor-vtype-row">
                      <select
                        className="ce-vtype-select"
                        data-vtype-for={variable.name}
                        aria-label={`النوع الدلالي لـ ${variable.name}`}
                        value={variable.vtype}
                        disabled={isFrozen || busy}
                        onChange={(event) =>
                          onCommitVariable(variable.name, currentValue, event.target.value)
                        }
                      >
                        {variableTypes.map((vt) => (
                          <option key={vt.key} value={vt.key}>
                            {vt.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <input
                      id={`var-in-${variable.name}`}
                      ref={(el) => registerVarInputRef(variable.name, el)}
                      className={`field-input${isEmpty || validationErr ? ' invalid' : ''}`}
                      data-var-input={variable.name}
                      value={currentValue}
                      placeholder="أدخل القيمة…"
                      disabled={isFrozen}
                      onChange={(event) => onVarLiveChange(variable.name, event.target.value)}
                      onBlur={() => {
                        if (!isFrozen && currentValue !== (variable.value ?? '')) {
                          onCommitVariable(variable.name, currentValue);
                        }
                      }}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' && !isFrozen) {
                          event.preventDefault();
                          onCommitVariable(variable.name, currentValue);
                        }
                      }}
                    />

                    {variable.vtype === 'amount' ? (
                      <>
                        <div className="inline-hint" data-amount-preview={variable.name}>
                          {!trimmed
                            ? 'أدخل مبلغًا لعرض التفقيط.'
                            : !amountEntry || amountEntry.status === 'loading'
                              ? 'جارٍ التفقيط…'
                              : amountEntry.status === 'error'
                                ? `قيمة غير صالحة: ${amountEntry.error || ''}`
                                : `القيمة المدخلة: ${trimmed} — المنسقة: ${amountEntry.normalized || trimmed} — بالحروف: ${amountEntry.text || ''} (صالح)`}
                        </div>
                        <div className="inline-hint">
                          للتفقيط في نص البند (بالحروف والأرقام دائمًا):{' '}
                          <code>[{variable.name}|amount_words_with_digits]</code>
                        </div>
                        {editorMode === 'markdown' && !isFrozen ? (
                          <button
                            type="button"
                            className="btn outline small"
                            data-insert-amount-letters={variable.name}
                            onClick={() => onInsertAmountLetters(variable.name)}
                          >
                            إدراج المبلغ بالحروف والأرقام في النص
                          </button>
                        ) : null}
                      </>
                    ) : null}

                    {variable.vtype === 'area' ? (
                      <>
                        <div className="inline-hint" data-area-preview={variable.name}>
                          {!trimmed
                            ? 'أدخل المساحة بالمتر المربع لعرض التفقيط.'
                            : !areaEntry || areaEntry.status === 'loading'
                              ? 'جارٍ التفقيط…'
                              : areaEntry.status === 'error'
                                ? `قيمة غير صالحة: ${areaEntry.error || ''}`
                                : `بالحروف والأرقام: ${areaEntry.text || ''}`}
                        </div>
                        <div className="inline-hint">
                          للتفقيط في نص البند (بالحروف والأرقام دائمًا):{' '}
                          <code>[{variable.name}|area_words_with_digits]</code>
                        </div>
                      </>
                    ) : null}

                    {validationErr ? <div className="inline-hint">{validationErr.message}</div> : null}
                  </div>
                );
              })
            ) : (
              <div className="muted" style={{ padding: '18px 4px', fontSize: 13 }}>
                {draft ? (
                  <>
                    لا توجد متغيرات بصيغة <code>[اسم المتغير]</code> في هذا النص.
                  </>
                ) : (
                  'ابدأ المسوّدة أولًا لظهور الحقول.'
                )}
              </div>
            )}
          </div>

          <div className="progressBox">
            <div className="progress-title">
              <span>اكتمال المتغيرات</span>
              <b>
                {filledCount}/{vars.length} ({pct}%)
              </b>
            </div>
            <div className="progressTrack">
              <div id="progress" style={{ width: `${pct}%` }} />
            </div>
          </div>
        </>
      ) : (
        <div className="field-scroll" style={{ paddingTop: 4 }}>
          {readiness ? (
            <>
              <div className={`auditTop${blockingCount ? ' alert' : ''}`}>
                <h3>
                  {blockingCount ? <WarnIcon size={18} /> : <CheckCircleIcon size={18} />}
                  <span>{readiness.headline}</span>
                </h3>
                <p>
                  {depot.is_approved
                    ? 'المسوّدة معتمدة ومختومة ببصمة الإشهاد.'
                    : blockingCount
                      ? 'أكمل النواقص التالية أو حمّل نسخة العمل للمراجعة قبل الاعتماد.'
                      : 'المسوّدة ونسخة العمل مستوفيتان وجاهزتان للاعتماد والتوقيع.'}
                </p>
              </div>

              <div className={`issue${wc.up_to_date ? ' pass' : ''}`}>
                {wc.up_to_date ? <CheckCircleIcon size={16} /> : <WarnIcon size={16} />}
                <div>
                  <strong>نسخة العمل للمراجعة</strong>
                  <div className="muted">
                    {wc.up_to_date
                      ? `مطابقة للمسوّدة الحالية (${String(wc.current_fingerprint || '').slice(0, 12)}…)`
                      : wc.reason || 'لم تُحمَّل نسخة العمل بعد'}
                  </div>
                  {!isFrozen ? (
                    <button
                      className="btn outline small"
                      type="button"
                      id="railWorkingCopyBtn"
                      style={{ marginTop: 6 }}
                      disabled={busy}
                      onClick={onDownloadWorkingCopy}
                    >
                      تحميل نسخة العمل (Word)
                    </button>
                  ) : null}
                </div>
              </div>

              <div className={`issue${signing.date ? ' pass' : ''}`}>
                <DateIcon size={16} />
                <div>
                  <strong>تاريخ العقد ({signing.rule_label || 'آخر تاريخ إمضاء'})</strong>
                  <div className="muted">
                    {signing.date
                      ? `${signing.date} (${signingCount} تواريخ مسجّلة)`
                      : 'لم تُسجَّل تواريخ إمضاء بعد'}
                  </div>
                  {!isFrozen ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      id="railSigningDatesBtn"
                      style={{ marginTop: 4 }}
                      onClick={onOpenSigningDates}
                    >
                      إدارة تواريخ الإمضاء
                    </button>
                  ) : null}
                </div>
              </div>

              {readinessBlocking.map((b, idx) => (
                <div className="issue" key={`blk-${idx}`}>
                  <WarnIcon size={16} />
                  <div>
                    <strong>{b.field || 'المسوّدة'}</strong>
                    <div className="muted">{b.message}</div>
                  </div>
                </div>
              ))}

              {readinessWarnings.map((w, idx) => (
                <div className="issue" key={`wrn-${idx}`}>
                  <WarnIcon size={16} />
                  <div>{w.message}</div>
                </div>
              ))}

              {!blockingCount && readinessWarnings.length === 0 ? (
                <div className="issue pass">
                  <CheckCircleIcon size={16} />
                  <span>لا توجد أخطاء أو تحذيرات في الصياغة.</span>
                </div>
              ) : null}
            </>
          ) : (
            <div className="muted" style={{ padding: '18px 4px', fontSize: 13 }}>
              اختر نموذجًا وابدأ المسوّدة لتقييم الجاهزية فورًا.
            </div>
          )}

          <div className="auditSub">
            <strong>بوابات المرحلة الحالية</strong>
          </div>
          {(detail.transitions ?? []).map((t) => (
            <div className={`issue${t.ok ? ' pass' : ''}`} key={`${t.source}-${t.target}`}>
              {t.ok ? <CheckCircleIcon size={16} /> : <WarnIcon size={16} />}
              <div>
                <strong>{t.label}</strong>
                {t.reasons.map((rsn, i) => (
                  <div className="inline-hint" key={i}>
                    {rsn}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </aside>
  );
}
