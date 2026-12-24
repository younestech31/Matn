import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { CeClause, CeDepotDetailResponse } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import {
  ArrowDownIcon,
  ArrowUpIcon,
  BracesIcon,
  CloseIcon,
  CopyIcon,
  EyeIcon,
  MoreIcon,
  PenIcon,
  PlusIcon,
  SettingsIcon,
  TrashIcon,
} from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

/* ------------------------------------------------------------------ ClauseDialog (add / edit) */
interface ClauseDialogProps {
  open: boolean;
  depotId: number;
  mode: 'add' | 'edit';
  pos: number | null;
  clause: CeClause | null;
  activeClausePos: number;
  clausesLength: number;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

export function ClauseDialog({
  open,
  depotId,
  mode,
  pos,
  clause,
  activeClausePos,
  clausesLength,
  onClose,
  onApplied,
}: ClauseDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const titleInputRef = useRef<HTMLInputElement | null>(null);
  const bodyRef = useRef<HTMLTextAreaElement | null>(null);
  const selectionRef = useRef<{ start: number; end: number } | null>(null);

  const isNew = mode === 'add' || pos == null;
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const initialBody = isNew ? '' : (clause?.body ?? '');
    setTitle(isNew ? '' : (clause?.title ?? ''));
    setBody(initialBody);
    setFormError(null);
    selectionRef.current = { start: initialBody.length, end: initialBody.length };
  }, [open, isNew, clause?.position, clause?.title, clause?.body]);

  const saveMutation = useMutation({
    mutationFn: () =>
      isNew
        ? api.clauseAdd({
            depot_id: depotId,
            title,
            body,
            after_pos: clausesLength > 0 ? activeClausePos : null,
          })
        : api.clauseUpdate({
            depot_id: depotId,
            pos: pos as number,
            title,
            body,
          }),
    onSuccess: (view) => {
      onApplied(view, isNew ? 'تمت إضافة البند الجديد' : 'تم تحديث البند');
      onClose();
    },
    onError: (err) => {
      setFormError(getErrorMessage(err, 'تعذّر حفظ البند'));
    },
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: titleInputRef,
  });

  if (!open) return null;

  const insertVariableToken = () => {
    const token = '[اسم المتغير]';
    const sel = selectionRef.current ?? { start: body.length, end: body.length };
    const start = Math.max(0, Math.min(sel.start, body.length));
    const end = Math.max(start, Math.min(sel.end, body.length));
    const nextBody = body.slice(0, start) + token + body.slice(end);
    setBody(nextBody);
    const nextInnerStart = start + 1;
    const nextInnerEnd = start + token.length - 1;
    selectionRef.current = { start: nextInnerStart, end: nextInnerEnd };
    window.requestAnimationFrame(() => {
      const area = bodyRef.current;
      if (!area) return;
      area.focus();
      area.setSelectionRange(nextInnerStart, nextInnerEnd);
    });
  };

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveMutation.isPending) return;
    setFormError(null);
    saveMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saveMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-clause-modal-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-clause-modal-title">
            {isNew ? <PlusIcon size={18} /> : <PenIcon size={18} />}
            <span>{isNew ? 'إضافة بند جديد' : `تحرير البند ${(pos ?? 0) + 1}`}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={saveMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form id="matnClauseForm" className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <label className="formlabel">
              عنوان البند *
              <input
                ref={titleInputRef}
                name="title"
                required
                value={title}
                placeholder="مثال: الثمن وطريقة الدفع"
                onChange={(e) => setTitle(e.target.value)}
                disabled={saveMutation.isPending}
              />
            </label>
            <label className="formlabel">
              متن البند (استخدم <code>[اسم المتغير]</code> و<code>**نص عريض**</code>)
              <textarea
                ref={bodyRef}
                name="body"
                rows={8}
                value={body}
                placeholder="حدد [المبلغ الإجمالي] المستحق من [المشتري] إلى [البائع]."
                onChange={(e) => {
                  selectionRef.current = {
                    start: e.target.selectionStart ?? e.target.value.length,
                    end: e.target.selectionEnd ?? e.target.value.length,
                  };
                  setBody(e.target.value);
                }}
                onSelect={() => {
                  if (bodyRef.current) {
                    selectionRef.current = {
                      start: bodyRef.current.selectionStart ?? body.length,
                      end: bodyRef.current.selectionEnd ?? body.length,
                    };
                  }
                }}
                onBlur={() => {
                  if (bodyRef.current) {
                    selectionRef.current = {
                      start: bodyRef.current.selectionStart ?? body.length,
                      end: bodyRef.current.selectionEnd ?? body.length,
                    };
                  }
                }}
                disabled={saveMutation.isPending}
              />
            </label>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? 'جارٍ الحفظ...' : isNew ? 'إضافة البند' : 'حفظ البند'}
            </button>
            {!isNew ? (
              <button
                className="btn outline"
                type="button"
                id="clInsertVar"
                disabled={saveMutation.isPending}
                onClick={insertVariableToken}
              >
                إدراج [متغير]
              </button>
            ) : null}
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={saveMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ ClauseOptionsDialog */
interface ClauseOptionsDialogProps {
  open: boolean;
  depotId: number;
  clause: CeClause | null;
  clausesLength: number;
  manualExcluded: number[];
  onClose: () => void;
  onEditClause: (clause: CeClause) => void;
  onOpenRule: (clause: CeClause) => void;
  onApplied: (view: CeDepotDetailResponse, message?: string) => void;
}

export function ClauseOptionsDialog({
  open,
  depotId,
  clause,
  clausesLength,
  manualExcluded,
  onClose,
  onEditClause,
  onOpenRule,
  onApplied,
}: ClauseOptionsDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const firstBtnRef = useRef<HTMLButtonElement | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setModalError(null);
  }, [open, clause?.position]);

  const actionMutation = useMutation({
    mutationFn: async (act: 'dup' | 'up' | 'down' | 'toggle' | 'del') => {
      if (!clause) throw new Error('البند غير محدد');
      const pos = clause.position;
      if (act === 'dup') return api.clauseDuplicate(depotId, pos);
      if (act === 'up') return api.clauseMove(depotId, pos, Math.max(0, pos - 1));
      if (act === 'down') {
        return api.clauseMove(depotId, pos, Math.min(clausesLength - 1, pos + 1));
      }
      if (act === 'toggle') {
        const nextSet = new Set(manualExcluded);
        if (nextSet.has(pos)) nextSet.delete(pos);
        else nextSet.add(pos);
        return api.setExclusions(depotId, Array.from(nextSet));
      }
      return api.clauseDelete(depotId, pos);
    },
    onSuccess: (view) => {
      onApplied(view);
      onClose();
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر تنفيذ العملية على البند')),
  });

  useDialogFocusTrap({
    open: open && clause != null,
    dialogRef,
    busy: actionMutation.isPending,
    onClose,
    initialFocusRef: firstBtnRef,
  });

  if (!open || !clause) return null;

  const pos = clause.position;
  const isExcluded = manualExcluded.includes(pos);

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !actionMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-clause-options-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-clause-options-title">
            <MoreIcon size={18} />
            <span>
              خيارات البند {pos + 1}: {clause.title}
            </span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={actionMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}

          <div className="stack">
            <button
              ref={firstBtnRef}
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending}
              onClick={() => {
                onClose();
                onEditClause(clause);
              }}
            >
              <PenIcon size={16} />
              <span className="itemText">
                <b>تحرير البند</b>
              </span>
            </button>
            <button
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending}
              onClick={() => actionMutation.mutate('dup')}
            >
              <CopyIcon size={16} />
              <span className="itemText">
                <b>تكرار البند</b>
              </span>
            </button>
            <button
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending}
              onClick={() => {
                onClose();
                onOpenRule(clause);
              }}
            >
              <SettingsIcon size={16} />
              <span className="itemText">
                <b>قاعدة إظهار/إخفاء شرطية</b>
              </span>
            </button>
            <button
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending}
              onClick={() => actionMutation.mutate('toggle')}
            >
              <EyeIcon size={16} />
              <span className="itemText">
                <b>{isExcluded ? 'إعادة تضمين البند في Word' : 'استثناء البند من Word'}</b>
              </span>
            </button>
            <button
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending || pos === 0}
              onClick={() => actionMutation.mutate('up')}
            >
              <ArrowUpIcon size={16} />
              <span className="itemText">
                <b>تحريك لأعلى</b>
              </span>
            </button>
            <button
              className="rowitem"
              type="button"
              disabled={actionMutation.isPending || pos >= clausesLength - 1}
              onClick={() => actionMutation.mutate('down')}
            >
              <ArrowDownIcon size={16} />
              <span className="itemText">
                <b>تحريك لأسفل</b>
              </span>
            </button>
            <button
              className="rowitem redText"
              type="button"
              disabled={actionMutation.isPending}
              onClick={() => actionMutation.mutate('del')}
            >
              <TrashIcon size={16} />
              <span className="itemText">
                <b>حذف البند</b>
              </span>
            </button>
          </div>
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={actionMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ ClauseRuleDialog */
interface ClauseRuleDialogProps {
  open: boolean;
  depotId: number;
  clause: CeClause | null;
  detail: CeDepotDetailResponse;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

const RULE_OPERATORS = [
  ['nonempty', 'غير فارغ'],
  ['empty', 'فارغ'],
  ['eq', 'يساوي'],
  ['neq', 'لا يساوي'],
  ['gt', 'أكبر من'],
  ['gte', 'أكبر أو يساوي'],
  ['lt', 'أصغر من'],
  ['lte', 'أصغر أو يساوي'],
] as const;

export function ClauseRuleDialog({
  open,
  depotId,
  clause,
  detail,
  onClose,
  onApplied,
}: ClauseRuleDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const selectRef = useRef<HTMLSelectElement | null>(null);

  const [varName, setVarName] = useState('');
  const [op, setOp] = useState('nonempty');
  const [value, setValue] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !clause) return;
    const current = detail.clause_rules?.[String(clause.position)];
    setVarName(current?.var || '');
    setOp(current?.op || 'nonempty');
    setValue(current?.value || '');
    setFormError(null);
  }, [open, clause, detail.clause_rules]);

  const saveMutation = useMutation({
    mutationFn: () =>
      api.clauseSetRule({
        depot_id: depotId,
        pos: (clause as CeClause).position,
        var: varName,
        op,
        value,
      }),
    onSuccess: (view) => {
      onApplied(view, 'تم تحديث قاعدة إظهار البند');
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر حفظ قاعدة البند')),
  });

  useDialogFocusTrap({
    open: open && clause != null,
    dialogRef,
    busy: saveMutation.isPending,
    onClose,
    initialFocusRef: selectRef,
  });

  if (!open || !clause) return null;

  const vars = detail.variables ?? [];

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saveMutation.isPending) return;
    setFormError(null);
    saveMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !saveMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-clause-rule-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-clause-rule-title">
            <SettingsIcon size={18} />
            <span>
              شرط إظهار البند {clause.position + 1}: {clause.title}
            </span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={saveMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <p className="explain">
              يتحكم الشرط في تضمين أو إخفاء هذا البند تلقائيًا قبل حقن العقد في Word، ويُحفظ مع
              المسوّدة.
            </p>
            <label className="formlabel">
              المتغير المرجعي
              <select
                ref={selectRef}
                name="var"
                value={varName}
                onChange={(e) => setVarName(e.target.value)}
                disabled={saveMutation.isPending}
              >
                <option value="">— دائم الظهور (بلا شرط) —</option>
                {vars.map((v) => (
                  <option key={v.name} value={v.name}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>

            <div className="ce-form-grid">
              <label className="formlabel">
                الشرط
                <select
                  name="op"
                  value={op}
                  onChange={(e) => setOp(e.target.value)}
                  disabled={saveMutation.isPending}
                >
                  {RULE_OPERATORS.map(([k, lbl]) => (
                    <option key={k} value={k}>
                      {lbl}
                    </option>
                  ))}
                </select>
              </label>
              <label className="formlabel">
                القيمة المقارنة
                <input
                  name="value"
                  value={value}
                  placeholder="اختياري"
                  onChange={(e) => setValue(e.target.value)}
                  disabled={saveMutation.isPending}
                />
              </label>
            </div>

            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={saveMutation.isPending}>
              {saveMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ الشرط'}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={saveMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ InsertVariableDialog */
interface InsertVariableDialogProps {
  open: boolean;
  depotId: number;
  clausePos: number;
  clauses: CeClause[];
  existingVarNames: string[];
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

export function InsertVariableDialog({
  open,
  depotId,
  clausePos,
  clauses,
  existingVarNames,
  onClose,
  onApplied,
}: InsertVariableDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [name, setName] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setName('');
      setFormError(null);
    }
  }, [open]);

  const targetClause = clauses.find((c) => c.position === clausePos) ?? clauses[0];

  const insertMutation = useMutation({
    mutationFn: () =>
      api.insertVariable(depotId, targetClause ? targetClause.position : 0, name.trim()),
    onSuccess: (view) => {
      onApplied(view, `تم إدراج [${name.trim()}] في البند`);
      onClose();
    },
    onError: (err) => setFormError(getErrorMessage(err, 'تعذّر إدراج المتغير')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: insertMutation.isPending,
    onClose,
    initialFocusRef: inputRef,
  });

  if (!open) return null;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (insertMutation.isPending || !name.trim()) return;
    setFormError(null);
    insertMutation.mutate();
  }

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !insertMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-insert-var-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-insert-var-title">
            <BracesIcon size={18} />
            <span>إدراج متغير في البند النشط</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={insertMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <form className="matn-modal-form-wrap" onSubmit={handleSubmit}>
          <div className="matn-modal-body">
            <label className="formlabel">
              اسم المتغير
              <input
                ref={inputRef}
                name="name"
                list="matnExistingVarsList"
                required
                value={name}
                placeholder="مثال: رقم القطعة"
                onChange={(e) => setName(e.target.value)}
                disabled={insertMutation.isPending}
              />
            </label>
            <datalist id="matnExistingVarsList">
              {existingVarNames.map((v) => (
                <option key={v} value={v} />
              ))}
            </datalist>
            {formError ? (
              <div className="notice warm matn-followup-error" role="alert">
                {formError}
              </div>
            ) : null}
          </div>

          <div className="matn-modal-foot">
            <button className="btn primary" type="submit" disabled={insertMutation.isPending}>
              {insertMutation.isPending
                ? 'جارٍ الإدراج...'
                : `إدراج في البند ${(targetClause?.position ?? 0) + 1}`}
            </button>
            <button
              className="btn outline"
              type="button"
              onClick={onClose}
              disabled={insertMutation.isPending}
            >
              إلغاء
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
