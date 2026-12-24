import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys } from '../../api/ceApi';
import type { CeDocsPolicy } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import { FolderIcon, PlusIcon } from '../../components/Icons';
import { useAppState } from '../../state/appState';

interface DocsPolicySectionProps {
  docsPolicies: CeDocsPolicy[];
  onNotify: (kind: 'ok' | 'error', message: string) => void;
}

export function DocsPolicySection({ docsPolicies, onNotify }: DocsPolicySectionProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const { state, dispatch } = useAppState();

  const [newDocLabel, setNewDocLabel] = useState('');
  const [newDocMandatory, setNewDocMandatory] = useState(true);

  const selectedType =
    state.selectedPolicyType &&
    docsPolicies.some((dp) => dp.type_label === state.selectedPolicyType)
      ? state.selectedPolicyType
      : (docsPolicies[0]?.type_label ?? '');

  const activePolicy =
    docsPolicies.find((dp) => dp.type_label === selectedType) ?? docsPolicies[0] ?? null;

  async function invalidatePolicyQueries() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.settings() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
    ]);
  }

  const toggleMutation = useMutation({
    mutationFn: ({ typeLabel, enforce }: { typeLabel: string; enforce: boolean }) =>
      api.setTypeDocsPolicy(typeLabel, enforce),
    onSuccess: async (_res, vars) => {
      await invalidatePolicyQueries();
      onNotify(
        'ok',
        vars.enforce
          ? `فُعّلت إلزامية الوثائق قبل الفهرسة لـ «${vars.typeLabel}»`
          : `أُعيدت الوثائق إلى الوضع الاختياري لـ «${vars.typeLabel}»`,
      );
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر تحديث سياسة الوثائق'));
    },
  });

  const saveDocMutation = useMutation({
    mutationFn: (params: { type_label: string; label: string; mandatory: boolean }) =>
      api.saveRequiredDocument(params),
    onSuccess: async (_res, vars) => {
      setNewDocLabel('');
      setNewDocMandatory(true);
      await invalidatePolicyQueries();
      onNotify('ok', `أُضيفت الوثيقة «${vars.label}»`);
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر إضافة الوثيقة'));
    },
  });

  const deleteDocMutation = useMutation({
    mutationFn: (docId: number) => api.deleteRequiredDocument(docId),
    onSuccess: async () => {
      await invalidatePolicyQueries();
      onNotify('ok', 'حُذفت الوثيقة من قائمة النوع');
    },
    onError: (err) => {
      onNotify('error', getErrorMessage(err, 'تعذّر حذف الوثيقة'));
    },
  });

  function handleAddDoc(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activePolicy) return;
    const trimmed = newDocLabel.trim();
    if (!trimmed) return;
    saveDocMutation.mutate({
      type_label: activePolicy.type_label,
      label: trimmed,
      mandatory: newDocMandatory,
    });
  }

  const busy =
    toggleMutation.isPending || saveDocMutation.isPending || deleteDocMutation.isPending;

  return (
    <section className="ce-card matn-settings-section" id="settingsDocsPolicySection">
      <div className="ce-card-head">
        <h2>
          <FolderIcon size={18} />
          <span>سياسة الوثائق الإلزامية حسب نوع العقد</span>
        </h2>
        {activePolicy ? (
          <span className={activePolicy.enforce_before_index ? 'ce-tag warn' : 'ce-tag ok'}>
            {activePolicy.enforce_before_index ? 'إلزامية قبل الفهرسة' : 'اختيارية افتراضيًا'}
          </span>
        ) : null}
      </div>

      <p className="explain">
        افتراضيًا تبقى المرفقات اختيارية ولا تمنع التحرير أو الفهرسة. يمكنك تفعيل إلزامية استكمال
        الوثائق قبل <strong>فهرسة العقد</strong> لنوع عقد محدد مع إدارة قائمة وثائقه.
      </p>

      {activePolicy ? (
        <>
          <div className="ce-form-grid matn-policy-controls">
            <label className="formlabel" htmlFor="docsPolicyTypeSel">
              نوع العقد
              <select
                id="docsPolicyTypeSel"
                value={activePolicy.type_label}
                onChange={(event) =>
                  dispatch({ type: 'setSelectedPolicyType', typeLabel: event.target.value })
                }
                disabled={busy}
              >
                {docsPolicies.map((dp) => (
                  <option key={dp.type_label} value={dp.type_label}>
                    {dp.type_label} ({dp.required_docs.length})
                  </option>
                ))}
              </select>
            </label>

            <label className="checkbox matn-policy-enforce-chk" htmlFor="docsPolicyEnforceChk">
              <input
                type="checkbox"
                id="docsPolicyEnforceChk"
                checked={activePolicy.enforce_before_index}
                disabled={busy}
                onChange={(event) =>
                  toggleMutation.mutate({
                    typeLabel: activePolicy.type_label,
                    enforce: event.target.checked,
                  })
                }
              />
              <span>إلزام إرفاق الوثائق الإلزامية قبل الفهرسة لهذا النوع</span>
            </label>
          </div>

          <div className="matn-policy-docs-list">
            {activePolicy.required_docs.length > 0 ? (
              activePolicy.required_docs.map((doc) => (
                <div className="ce-doc-row" key={doc.id}>
                  <div>
                    <strong>{doc.label}</strong>
                    <span
                      className={doc.mandatory ? 'ce-tag warn' : 'ce-tag'}
                      style={{ marginInlineStart: 6 }}
                    >
                      {doc.mandatory ? 'إلزامية عند التفعيل' : 'اختيارية'}
                    </span>
                  </div>
                  <button
                    className="btn outline small redText"
                    type="button"
                    disabled={busy}
                    aria-label={`حذف الوثيقة ${doc.label}`}
                    onClick={() => deleteDocMutation.mutate(doc.id)}
                  >
                    حذف
                  </button>
                </div>
              ))
            ) : (
              <div className="muted matn-policy-empty">لا توجد وثائق مسجّلة لهذا النوع حاليًا.</div>
            )}
          </div>

          <form className="inline matn-policy-add-form" onSubmit={handleAddDoc}>
            <label className="formlabel matn-policy-add-input" htmlFor="docsPolicyLabelInput">
              إضافة وثيقة لهذا النوع *
              <input
                id="docsPolicyLabelInput"
                name="label"
                required
                placeholder="مثال: نسخة من بطاقة التعريف الوطنية"
                value={newDocLabel}
                onChange={(event) => setNewDocLabel(event.target.value)}
                disabled={busy}
              />
            </label>

            <label className="checkbox matn-policy-mandatory-chk" htmlFor="docsPolicyMandatoryChk">
              <input
                id="docsPolicyMandatoryChk"
                type="checkbox"
                name="mandatory"
                checked={newDocMandatory}
                onChange={(event) => setNewDocMandatory(event.target.checked)}
                disabled={busy}
              />
              <span>وثيقة إلزامية</span>
            </label>

            <button className="btn primary small" type="submit" disabled={busy}>
              <PlusIcon size={15} />
              <span>إضافة الوثيقة</span>
            </button>
          </form>
        </>
      ) : (
        <div className="muted">لا توجد أنواع عقود معرفة بعد.</div>
      )}
    </section>
  );
}
