import { useEffect, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import type { CeClause, CeDepotDetailResponse, CeKeyLabelItem } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, ScalesIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface GrammarDialogProps {
  open: boolean;
  depotId: number;
  grammarRoles: CeKeyLabelItem[];
  clauses: CeClause[];
  activeClausePos: number;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
  onNotify: (msg: string) => void;
}

export function GrammarDialog({
  open,
  depotId,
  grammarRoles,
  clauses,
  activeClausePos,
  onClose,
  onApplied,
  onNotify,
}: GrammarDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const roleSelectRef = useRef<HTMLSelectElement | null>(null);

  const [tab, setTab] = useState<'inflect' | 'tafqeet'>('inflect');
  const [roleKey, setRoleKey] = useState('');
  const [gender, setGender] = useState('m');
  const [count, setCount] = useState('singular');
  const [grammaticalCase, setGrammaticalCase] = useState('nom');
  const [definite, setDefinite] = useState(true);
  const [inflectResult, setInflectResult] = useState<{ word: string; phrase: string }>({
    word: '',
    phrase: '',
  });

  const [tfKind, setTfKind] = useState('amount');
  const [tfValue, setTfValue] = useState('');
  const [tfCase, setTfCase] = useState<'nom' | 'gen'>('nom');
  const [tfPreview, setTfPreview] = useState('—');

  const [modalError, setModalError] = useState<string | null>(null);
  const tfSeqRef = useRef(0);

  useEffect(() => {
    if (!open) return;
    setTab('inflect');
    setRoleKey(grammarRoles[0]?.key || '');
    setGender('m');
    setCount('singular');
    setGrammaticalCase('nom');
    setDefinite(true);
    setTfKind('amount');
    setTfValue('');
    setTfCase('nom');
    setTfPreview('—');
    setModalError(null);
  }, [open, grammarRoles]);

  useEffect(() => {
    if (!open || !roleKey) return;
    let cancelled = false;
    setModalError(null);
    void api
      .grammarCompute({
        role_key: roleKey,
        gender,
        count,
        grammatical_case: grammaticalCase,
        definite,
      })
      .then((res) => {
        if (!cancelled) setInflectResult(res);
      })
      .catch((err) => {
        if (!cancelled) setModalError(getErrorMessage(err, 'تعذّر حساب التصريف'));
      });
    return () => {
      cancelled = true;
    };
  }, [api, open, roleKey, gender, count, grammaticalCase, definite]);

  useEffect(() => {
    if (!open || tab !== 'tafqeet') return;
    const seq = ++tfSeqRef.current;
    const trimmed = tfValue.trim();
    setModalError(null);
    if (!trimmed) {
      setTfPreview('—');
      return;
    }
    setTfPreview('جارٍ التحويل…');
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.tafqeet(tfKind, trimmed, tfCase);
        if (seq === tfSeqRef.current) {
          setTfPreview(res.text);
        }
      } catch (err) {
        if (seq !== tfSeqRef.current) return;
        setTfPreview('—');
        setModalError(getErrorMessage(err, 'تعذّر التفقيط'));
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [api, open, tab, tfKind, tfValue, tfCase]);

  const appendMutation = useMutation({
    mutationFn: () => {
      const targetClause = clauses[activeClausePos] ?? clauses[0];
      if (!targetClause) throw new Error('لا يوجد بند نشط');
      return api.appendGrammarPhrase(depotId, targetClause.position, inflectResult.phrase);
    },
    onSuccess: (view) => {
      onApplied(view, 'تم إدراج الصياغة في البند');
      onClose();
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر إدراج الصياغة')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: appendMutation.isPending,
    onClose,
    initialFocusRef: roleSelectRef,
  });

  if (!open) return null;

  const copyText = (text: string, label: string) => {
    if (navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(text);
    }
    onNotify(label);
  };

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !appendMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-grammar-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-grammar-title">
            <ScalesIcon size={18} />
            <span>الصياغة القانونية العربية والتفقيط</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={appendMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <div className="subtab">
            <button
              type="button"
              className={tab === 'inflect' ? 'on' : undefined}
              onClick={() => setTab('inflect')}
            >
              تصريف الصفات والإعراب
            </button>
            <button
              type="button"
              className={tab === 'tafqeet' ? 'on' : undefined}
              onClick={() => setTab('tafqeet')}
            >
              تحويل الأرقام والمبالغ والتواريخ
            </button>
          </div>

          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}

          {tab === 'inflect' ? (
            <div>
              <div className="ce-form-grid">
                <label className="formlabel">
                  الصفة القانونية
                  <select
                    ref={roleSelectRef}
                    value={roleKey}
                    onChange={(e) => setRoleKey(e.target.value)}
                  >
                    {grammarRoles.map((r) => (
                      <option key={r.key} value={r.key}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="formlabel">
                  النوع
                  <select value={gender} onChange={(e) => setGender(e.target.value)}>
                    <option value="m">مذكر</option>
                    <option value="f">مؤنث</option>
                  </select>
                </label>
                <label className="formlabel">
                  العدد
                  <select value={count} onChange={(e) => setCount(e.target.value)}>
                    <option value="singular">مفرد</option>
                    <option value="dual">مثنى</option>
                    <option value="plural">جمع</option>
                  </select>
                </label>
                <label className="formlabel">
                  الحالة الإعرابية
                  <select
                    value={grammaticalCase}
                    onChange={(e) => setGrammaticalCase(e.target.value)}
                  >
                    <option value="nom">مرفوع</option>
                    <option value="acc">منصوب / مجرور</option>
                  </select>
                </label>
              </div>
              <label className="checkbox" style={{ marginTop: 6 }}>
                <input
                  type="checkbox"
                  checked={definite}
                  onChange={(e) => setDefinite(e.target.checked)}
                />
                <span>معرّف بـ «ال»</span>
              </label>

              <div className="gram-preview">
                {inflectResult.phrase ? `${inflectResult.phrase}  (${inflectResult.word})` : '—'}
              </div>

              <div className="inline" style={{ gap: 8, flexWrap: 'wrap' }}>
                <button
                  className="btn outline small"
                  type="button"
                  onClick={() => copyText(inflectResult.word, 'تم نسخ الكلمة')}
                >
                  نسخ الكلمة
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  onClick={() => copyText(inflectResult.phrase, 'تم نسخ العبارة')}
                >
                  نسخ العبارة الكاملة
                </button>
                {clauses.length > 0 ? (
                  <button
                    className="btn primary small"
                    type="button"
                    disabled={appendMutation.isPending || !inflectResult.phrase}
                    onClick={() => appendMutation.mutate()}
                  >
                    إدراج في البند النشط
                  </button>
                ) : null}
              </div>
            </div>
          ) : (
            <div>
              <div className="ce-form-grid">
                <label className="formlabel">
                  نوع التحويل
                  <select value={tfKind} onChange={(e) => setTfKind(e.target.value)}>
                    <option value="amount">مبلغ مالي (دج)</option>
                    <option value="number">عدد</option>
                    <option value="area">مساحة (متر مربع)</option>
                    <option value="date">تاريخ (YYYY-MM-DD أو DD/MM/YYYY)</option>
                  </select>
                </label>
                <label className="formlabel">
                  القيمة
                  <input
                    value={tfValue}
                    placeholder="مثال: 2500000"
                    dir="ltr"
                    onChange={(e) => setTfValue(e.target.value)}
                  />
                </label>
                <label className="formlabel">
                  الإعراب
                  <select
                    value={tfCase}
                    onChange={(e) => setTfCase(e.target.value as 'nom' | 'gen')}
                  >
                    <option value="nom">مرفوع (ثلاثون)</option>
                    <option value="gen">مجرور أو منصوب (ثلاثين)</option>
                  </select>
                </label>
              </div>
              <div className="gram-preview">{tfPreview}</div>
              <div className="inline" style={{ gap: 8 }}>
                <button
                  className="btn outline small"
                  type="button"
                  onClick={() => {
                    if (tfPreview && tfPreview !== '—' && tfPreview !== 'جارٍ التحويل…') {
                      copyText(tfPreview, 'تم نسخ التفقيط');
                    }
                  }}
                >
                  نسخ النتيجة
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  onClick={() => {
                    setTfValue('');
                    setTfPreview('—');
                  }}
                >
                  مسح
                </button>
              </div>
            </div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={appendMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
