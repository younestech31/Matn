import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { normalizeDepotDetail } from '../../../api/ceApi';
import type { CeDepotDetailResponse, CePartyRecord, CeVariable } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, LinkIcon, PlusIcon, UsersIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface PartiesDialogProps {
  open: boolean;
  depotId: number;
  detail: CeDepotDetailResponse;
  isFrozen: boolean;
  onClose: () => void;
  onApplied: (view?: CeDepotDetailResponse, message?: string) => void;
}

type PartiesViewMode =
  | { kind: 'list' }
  | { kind: 'form'; party: CePartyRecord | null }
  | { kind: 'bind'; partyId: string };

export function PartiesDialog({
  open,
  depotId,
  detail,
  isFrozen,
  onClose,
  onApplied,
}: PartiesDialogProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const addBtnRef = useRef<HTMLButtonElement | null>(null);

  const [viewMode, setViewMode] = useState<PartiesViewMode>({ kind: 'list' });
  const [modalError, setModalError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Party form state
  const [partyKind, setPartyKind] = useState('individual');
  const [name, setName] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [capacity, setCapacity] = useState('');
  const [address, setAddress] = useState('');
  const [membersRaw, setMembersRaw] = useState('');
  const [repName, setRepName] = useState('');
  const [repRole, setRepRole] = useState('');
  const [repBasis, setRepBasis] = useState('');

  // Bind form state
  const [bindVarName, setBindVarName] = useState('');
  const [bindRoleLabel, setBindRoleLabel] = useState('');

  useEffect(() => {
    if (!open) return;
    setViewMode({ kind: 'list' });
    setModalError(null);
    setNotice(null);
  }, [open]);

  const partiesQuery = useQuery({
    queryKey: ['ce', 'parties_list'],
    queryFn: () => api.partiesList(),
    enabled: open,
    staleTime: 0,
  });

  const savePartyMutation = useMutation({
    mutationFn: () => {
      const existing = viewMode.kind === 'form' ? viewMode.party : null;
      return api.partySave(
        {
          kind: partyKind,
          name,
          identifier,
          capacity,
          address,
          members_raw: membersRaw,
          representative: repName.trim()
            ? { name: repName.trim(), role: repRole, basis: repBasis }
            : null,
        },
        existing ? existing.id : null,
      );
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ce', 'parties_list'] });
      setNotice('تم حفظ سجل الطرف');
      setViewMode({ kind: 'list' });
      setModalError(null);
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر حفظ سجل الطرف')),
  });

  const deletePartyMutation = useMutation({
    mutationFn: (partyId: string) => api.partyDelete(partyId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['ce', 'parties_list'] });
      setNotice('حُذف الطرف من السجل (اللقطات المرتبطة بعقود سابقة محفوظة)');
      setModalError(null);
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر حذف الطرف')),
  });

  const bindMutation = useMutation({
    mutationFn: () => {
      if (viewMode.kind !== 'bind') throw new Error('الطرف غير محدد');
      return api.partyBind({
        depot_id: depotId,
        party_id: viewMode.partyId,
        var_name: bindVarName,
        role_label: bindRoleLabel,
      });
    },
    onSuccess: (res) => {
      onApplied(
        res.view ? normalizeDepotDetail(res.view) : undefined,
        'تم ربط الطرف وحفظ لقطته المجمّدة داخل العقد',
      );
      setNotice('تم ربط الطرف وحفظ لقطته المجمّدة داخل العقد');
      setViewMode({ kind: 'list' });
      setModalError(null);
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر ربط الطرف')),
  });

  const unbindMutation = useMutation({
    mutationFn: (varName: string) => api.partyUnbind(depotId, varName),
    onSuccess: (res) => {
      onApplied(res.view ? normalizeDepotDetail(res.view) : undefined, 'تم فصل الربط');
      setNotice('تم فصل الربط');
      setModalError(null);
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر فصل الربط')),
  });

  const busy =
    savePartyMutation.isPending ||
    deletePartyMutation.isPending ||
    bindMutation.isPending ||
    unbindMutation.isPending;

  useDialogFocusTrap({
    open,
    dialogRef,
    busy,
    onClose,
    initialFocusRef: addBtnRef,
  });

  if (!open) return null;

  const rows = partiesQuery.data?.rows ?? [];
  const vars: CeVariable[] = detail.variables ?? [];
  const bindings = detail.party_bindings ?? {};
  const hasDraft = Boolean(detail.draft);

  const openPartyForm = (existing: CePartyRecord | null) => {
    setPartyKind(existing?.kind || 'individual');
    setName(existing?.name || '');
    setIdentifier(existing?.identifier || '');
    setCapacity(existing?.capacity || '');
    setAddress(existing?.address || '');
    setMembersRaw(
      (existing?.members ?? [])
        .map((m) => [m.name, m.identifier || '', m.share || ''].join(' | '))
        .join('\n'),
    );
    setRepName(existing?.representative?.name || '');
    setRepRole(existing?.representative?.role || '');
    setRepBasis(existing?.representative?.basis || '');
    setModalError(null);
    setViewMode({ kind: 'form', party: existing });
  };

  const openBindForm = (partyId: string) => {
    setBindVarName(vars[0]?.name || '');
    setBindRoleLabel('');
    setModalError(null);
    setViewMode({ kind: 'bind', partyId });
  };

  function handleSavePartySubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setModalError(null);
    savePartyMutation.mutate();
  }

  function handleBindSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !bindVarName) return;
    setModalError(null);
    bindMutation.mutate();
  }

  const modalTitle =
    viewMode.kind === 'form'
      ? viewMode.party
        ? 'تعديل سجل طرف'
        : 'إضافة طرف جديد'
      : viewMode.kind === 'bind'
        ? 'ربط طرف بمتغير في العقد'
        : 'سجل الأطراف والتمثيل واللقطات المجمّدة';

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className={`matn-modal${viewMode.kind === 'bind' ? '' : ' matn-modal-wide'}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-parties-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-parties-title">
            {viewMode.kind === 'bind' ? <LinkIcon size={18} /> : <UsersIcon size={18} />}
            <span>{modalTitle}</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        {viewMode.kind === 'form' ? (
          <form className="matn-modal-form-wrap" onSubmit={handleSavePartySubmit}>
            <div className="matn-modal-body">
              {modalError ? (
                <div className="notice warm matn-followup-notice" role="alert">
                  {modalError}
                </div>
              ) : null}
              <div className="ce-form-grid">
                <label className="formlabel">
                  نوع الطرف
                  <select
                    name="kind"
                    value={partyKind}
                    onChange={(e) => setPartyKind(e.target.value)}
                    disabled={busy}
                  >
                    <option value="individual">شخص طبيعي</option>
                    <option value="group">مجموعة / شركاء</option>
                    <option value="entity">شخص معنوي</option>
                  </select>
                </label>
                <label className="formlabel">
                  الاسم الكامل / التسمية *
                  <input
                    name="name"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    disabled={busy}
                  />
                </label>
                <label className="formlabel">
                  رقم التعريف / السجل التجاري
                  <input
                    name="identifier"
                    value={identifier}
                    dir="ltr"
                    onChange={(e) => setIdentifier(e.target.value)}
                    disabled={busy}
                  />
                </label>
                <label className="formlabel">
                  الصفة
                  <input
                    name="capacity"
                    value={capacity}
                    placeholder="بائع / مشترٍ / مؤجر…"
                    onChange={(e) => setCapacity(e.target.value)}
                    disabled={busy}
                  />
                </label>
              </div>
              <label className="formlabel">
                العنوان
                <input
                  name="address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  disabled={busy}
                />
              </label>
              {partyKind === 'group' ? (
                <label className="formlabel">
                  أعضاء المجموعة (سطر لكل شريك: الاسم | رقم الهوية | الحصة)
                  <textarea
                    name="members_raw"
                    rows={3}
                    value={membersRaw}
                    onChange={(e) => setMembersRaw(e.target.value)}
                    disabled={busy}
                  />
                </label>
              ) : null}
              <hr className="matn-modal-sep" />
              <div className="sub">الممثّل القانوني (اختياري)</div>
              <div className="ce-form-grid">
                <label className="formlabel">
                  اسم الممثّل
                  <input
                    name="rep_name"
                    value={repName}
                    onChange={(e) => setRepName(e.target.value)}
                    disabled={busy}
                  />
                </label>
                <label className="formlabel">
                  صفة التمثيل
                  <input
                    name="rep_role"
                    value={repRole}
                    placeholder="وكيل / مسيّر"
                    onChange={(e) => setRepRole(e.target.value)}
                    disabled={busy}
                  />
                </label>
              </div>
              <label className="formlabel">
                سند التمثيل
                <input
                  name="rep_basis"
                  value={repBasis}
                  placeholder="مثال: وكالة موثقة رقم..."
                  onChange={(e) => setRepBasis(e.target.value)}
                  disabled={busy}
                />
              </label>
            </div>
            <div className="matn-modal-foot">
              <button className="btn primary" type="submit" disabled={busy}>
                {savePartyMutation.isPending ? 'جارٍ الحفظ...' : 'حفظ الطرف'}
              </button>
              <button
                className="btn outline"
                type="button"
                disabled={busy}
                onClick={() => setViewMode({ kind: 'list' })}
              >
                رجوع
              </button>
            </div>
          </form>
        ) : viewMode.kind === 'bind' ? (
          <form className="matn-modal-form-wrap" onSubmit={handleBindSubmit}>
            <div className="matn-modal-body">
              {modalError ? (
                <div className="notice warm matn-followup-notice" role="alert">
                  {modalError}
                </div>
              ) : null}
              <label className="formlabel">
                اختر المتغير
                <select
                  name="var_name"
                  value={bindVarName}
                  onChange={(e) => setBindVarName(e.target.value)}
                  disabled={busy}
                >
                  {vars.map((v) => (
                    <option key={v.name} value={v.name}>
                      {v.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="formlabel">
                وصف الدور داخل العقد
                <input
                  name="role_label"
                  value={bindRoleLabel}
                  placeholder="مثال: البائع / المشتري / المؤجر"
                  onChange={(e) => setBindRoleLabel(e.target.value)}
                  disabled={busy}
                />
              </label>
            </div>
            <div className="matn-modal-foot">
              <button className="btn primary" type="submit" disabled={busy}>
                {bindMutation.isPending ? 'جارٍ الربط...' : 'ربط وحفظ اللقطة'}
              </button>
              <button
                className="btn outline"
                type="button"
                disabled={busy}
                onClick={() => setViewMode({ kind: 'list' })}
              >
                رجوع
              </button>
            </div>
          </form>
        ) : (
          <>
            <div className="matn-modal-body">
              <p className="explain">
                تُحفظ الأسماء المتشابهة بسجلات مستقلة دون دمج تلقائي. عند ربط طرف بمتغير داخل العقد
                تُحفظ <strong>لقطة مجمّدة</strong> داخل المسوّدة.
              </p>

              {notice ? <div className="notice matn-followup-notice">{notice}</div> : null}
              {modalError ? (
                <div className="notice warm matn-followup-notice" role="alert">
                  {modalError}
                </div>
              ) : null}

              <div style={{ marginBottom: 12 }}>
                <button
                  ref={addBtnRef}
                  className="btn primary small"
                  type="button"
                  id="partyAddBtn"
                  disabled={busy}
                  onClick={() => openPartyForm(null)}
                >
                  <PlusIcon size={15} />
                  <span>إضافة طرف جديد</span>
                </button>
              </div>

              {partiesQuery.isPending ? (
                <p className="muted" aria-busy="true">
                  جارٍ تحميل سجل الأطراف...
                </p>
              ) : partiesQuery.isError ? (
                <div className="notice warm" role="alert">
                  {getErrorMessage(partiesQuery.error, 'تعذّر تحميل سجل الأطراف')}
                </div>
              ) : rows.length > 0 ? (
                rows.map((p) => (
                  <div className="party-card" key={p.id}>
                    <div className="party-head">
                      <strong>{p.name}</strong>
                      <span className="ce-tag">
                        {p.kind === 'group'
                          ? 'مجموعة / شركاء'
                          : p.kind === 'entity'
                            ? 'شخص معنوي'
                            : 'شخص طبيعي'}{' '}
                        · v{p.version ?? 1}
                      </span>
                    </div>
                    <div className="muted" style={{ fontSize: 13 }}>
                      {p.summary}
                    </div>
                    <div className="inline" style={{ gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
                      {hasDraft && !isFrozen && vars.length > 0 ? (
                        <button
                          className="btn ghost small"
                          type="button"
                          disabled={busy}
                          onClick={() => openBindForm(p.id)}
                        >
                          ربط بمتغير في العقد
                        </button>
                      ) : null}
                      <button
                        className="btn outline small"
                        type="button"
                        disabled={busy}
                        onClick={() => openPartyForm(p)}
                      >
                        تعديل
                      </button>
                      <button
                        className="btn outline small redText"
                        type="button"
                        disabled={busy}
                        onClick={() => deletePartyMutation.mutate(p.id)}
                      >
                        حذف من السجل
                      </button>
                    </div>
                  </div>
                ))
              ) : (
                <div className="notice">
                  لا توجد أطراف مسجلة بعد. أضف طرفًا فرديًا أو مجموعة شركاء أو شركة مع ممثّلها
                  القانوني.
                </div>
              )}

              {Object.keys(bindings).length > 0 ? (
                <>
                  <hr className="matn-modal-sep" />
                  <div className="sub">الأطراف المرتبطة بهذه المسوّدة (لقطات مجمّدة)</div>
                  {Object.values(bindings).map((b) => (
                    <div className="ce-doc-row" key={b.var_name}>
                      <div>
                        <strong>[{b.var_name}]</strong> — {b.display_value}
                        <div className="muted">
                          دور: {b.role_label || ''} · لقطة v{b.party_version ?? 1}
                        </div>
                      </div>
                      {!isFrozen ? (
                        <button
                          className="btn outline small redText"
                          type="button"
                          disabled={busy}
                          onClick={() => unbindMutation.mutate(b.var_name)}
                        >
                          فصل
                        </button>
                      ) : null}
                    </div>
                  ))}
                </>
              ) : null}
            </div>

            <div className="matn-modal-foot">
              <button className="btn outline" type="button" onClick={onClose} disabled={busy}>
                إغلاق
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
