import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ceQueryKeys, normalizeDepotDetail } from '../../api/ceApi';
import type { CeDepotDetailResponse } from '../../api/ceTypes';
import { getErrorMessage } from '../../api/errors';
import { useCeApi } from '../../app/AppProviders';
import {
  DateIcon,
  DownloadIcon,
  FolderIcon,
  LinkIcon,
  ListCheckIcon,
} from '../../components/Icons';
import { fmtBytes, shortDate, stateTagClass } from '../../lib/format';

interface EditorLifecyclePanelProps {
  detail: CeDepotDetailResponse;
  isFrozen: boolean;
  busy: boolean;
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

export function EditorLifecyclePanel({
  detail,
  isFrozen,
  busy,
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
}: EditorLifecyclePanelProps) {
  const api = useCeApi();
  const queryClient = useQueryClient();
  const metaQuery = useQuery({
    queryKey: ceQueryKeys.meta(),
    queryFn: () => api.meta(),
  });

  const exportTemplates = detail.export_templates ?? [];
  const [selectedExportTpl, setSelectedExportTpl] = useState<string>(
    () => exportTemplates[0]?.key || 'acte',
  );

  const states = metaQuery.data?.states ?? [];
  const lic = metaQuery.data?.license;
  const licenseBlocked = Boolean(lic?.enforced && !lic?.licensed);

  const depot = detail.depot;
  const draft = detail.draft ?? null;
  const currentIdx = states.findIndex((s) => s.key === depot.state);
  const docs = detail.documents ?? [];
  const files = detail.files ?? [];
  const officialFiles = files.filter((f) => f.mode !== 'working');
  const regs = (detail.integrations ?? []).filter((i) => i.kind === 'registration');
  const pubs = (detail.integrations ?? []).filter((i) => i.kind === 'publication');
  const deliveries = detail.deliveries ?? [];
  const archives = detail.archives ?? [];
  const wc = detail.working_copy ?? {};
  const signing = detail.signing ?? {};
  const signingDates = signing.dates ?? detail.signing_dates ?? [];
  const canExportOfficial = Boolean(
    detail.attestation && depot.is_approved && depot.is_indexed,
  );
  const dc = detail.docs_completeness;
  const dcCls = dc?.blocking
    ? 'bad'
    : dc?.status === 'user_confirmed'
      ? 'ok'
      : dc?.status === 'has_attachments'
        ? 'gold'
        : '';
  const missingLabels = dc?.requiredMissingLabels ?? detail.requiredMissingLabels ?? [];

  const invalidateDepot = async (nextView?: CeDepotDetailResponse) => {
    if (nextView) {
      queryClient.setQueryData(ceQueryKeys.depotDetail(depot.id), normalizeDepotDetail(nextView));
    }
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotDetail(depot.id) }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.depotsAll() }),
      queryClient.invalidateQueries({ queryKey: ceQueryKeys.dashboard() }),
    ]);
  };

  const advanceMutation = useMutation({
    mutationFn: (target: string) => api.advance(depot.id, target),
    onSuccess: async (view) => {
      onNotify('تم تنفيذ الانتقال بنجاح', 'ok');
      await invalidateDepot(view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر تنفيذ الانتقال'), 'error'),
  });

  const openWcMutation = useMutation({
    mutationFn: () => api.openWorkingCopy(depot.id, 'acte'),
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر فتح نسخة العمل'), 'error'),
  });

  const revealWcMutation = useMutation({
    mutationFn: () => api.revealWorkingCopy(depot.id, 'acte'),
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر فتح المجلد'), 'error'),
  });

  const attachMutation = useMutation({
    mutationFn: async (label: string) => {
      const picked = await api.adapter.pickOpenFile({
        caption: 'اختر ملف الوثيقة المرفقة',
        accept: '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png',
        filter: 'وثائق (PDF/JPG/PNG) (*.pdf *.jpg *.jpeg *.png)',
      });
      if (!picked) return null;
      const res = await api.attachDocument({
        depot_id: depot.id,
        label,
        filename: picked.filename,
        source_path: picked.source_path,
      });
      return { filename: picked.filename, view: res.view };
    },
    onSuccess: async (res) => {
      if (!res) return;
      onNotify(`تم إرفاق «${res.filename}» ببصمة SHA-256`, 'ok');
      await invalidateDepot(res.view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر إرفاق الوثيقة'), 'error'),
  });

  const detachMutation = useMutation({
    mutationFn: (label: string) => api.detachDocument(depot.id, label),
    onSuccess: async (view) => {
      onNotify('تم فصل المرفق', 'ok');
      await invalidateDepot(view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر فصل المرفق'), 'error'),
  });

  const toggleDocsMutation = useMutation({
    mutationFn: (nextComplete: boolean) => api.setDocsComplete(depot.id, nextComplete),
    onSuccess: async (view, nextComplete) => {
      onNotify(
        nextComplete
          ? 'تم تسجيل تأكيد المستخدم لاكتمال الملف (مؤشر معلوماتي)'
          : 'تم إلغاء تأكيد اكتمال الملف',
        'ok',
      );
      await invalidateDepot(view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر تحديث مؤشر الوثائق'), 'error'),
  });

  const exportDocxMutation = useMutation({
    mutationFn: async (tplKey: string) => {
      const res = await api.exportDocument(depot.id, tplKey);
      const saved = await api.saveGeneratedFile(res.file.id);
      return { res, saved };
    },
    onSuccess: async ({ res, saved }) => {
      onNotify(
        saved.cancelled
          ? 'تم توليد وحفظ الملف في الخزنة'
          : `تم حفظ الملف: ${String(saved.filename || '')}`,
        'ok',
      );
      await invalidateDepot(res.view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر التصدير الرسمي'), 'error'),
  });

  const downloadFileMutation = useMutation({
    mutationFn: (fileId: number) => api.saveGeneratedFile(fileId),
    onSuccess: (saved) => {
      if (!saved.cancelled) {
        onNotify(`تم حفظ الملف: ${String(saved.filename || '')}`, 'ok');
      }
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر استخراج الملف'), 'error'),
  });

  const exportPdfMutation = useMutation({
    mutationFn: (generatedId: number) => api.exportPdf(depot.id, generatedId),
    onSuccess: async (res) => {
      const note = res.file?.note ? ` — ${res.file.note}` : '';
      onNotify((res.file?.faithful ? 'تم تصدير PDF مطابق' : 'تم تصدير PDF بديل') + note, 'ok');
      await invalidateDepot(res.view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر تصدير PDF'), 'error'),
  });

  const receiptMutation = useMutation({
    mutationFn: async ({ deliveryId, asPdf }: { deliveryId: number; asPdf: boolean }) => {
      const res = await api.deliveryReceipt(depot.id, deliveryId, asPdf);
      if (res.file_id) {
        await api.saveGeneratedFile(res.file_id);
      }
      return res;
    },
    onSuccess: async (res) => {
      onNotify(
        res.receipt?.reprint
          ? `تم إصدار نسخة معادة #${res.receipt.print_no ?? ''}`
          : 'تم إصدار وصل التسليم الرسمي',
        'ok',
      );
      await invalidateDepot(res.view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر إصدار وصل التسليم'), 'error'),
  });

  const archiveMutation = useMutation({
    mutationFn: () => api.archivePackage(depot.id),
    onSuccess: async (res) => {
      onNotify('تم إنشاء حزمة الأرشيف وتوثيق بصمتها', 'ok');
      await invalidateDepot(res.view);
    },
    onError: (err) => onNotify(getErrorMessage(err, 'تعذّر إنشاء حزمة الأرشيف'), 'error'),
  });

  const localBusy =
    busy ||
    advanceMutation.isPending ||
    attachMutation.isPending ||
    detachMutation.isPending ||
    toggleDocsMutation.isPending ||
    exportDocxMutation.isPending ||
    exportPdfMutation.isPending ||
    receiptMutation.isPending ||
    archiveMutation.isPending;

  const tplValue = exportTemplates.some((t) => t.key === selectedExportTpl)
    ? selectedExportTpl
    : exportTemplates[0]?.key || '';

  return (
    <div className="matn-editor-lifecycle-wrap">
      <div className="ce-card">
        <div className="ce-card-head">
          <h2>
            <ListCheckIcon size={18} />
            <span>مسار دورة الحياة ({states.length} مراحل محروسة)</span>
          </h2>
          <div className="inline" style={{ gap: 6 }}>
            <span className={`ce-tag ${depot.is_approved ? 'ok' : ''}`}>
              {depot.is_approved ? 'معتمد' : 'غير معتمد'}
            </span>
            <span className={`ce-tag ${depot.is_indexed ? 'ok' : 'gold'}`}>
              {depot.is_indexed ? 'مفهرس' : 'غير مفهرس'}
            </span>
            <span className={`ce-tag ${stateTagClass(depot.state)}`}>
              {detail.state_label || depot.state}
            </span>
          </div>
        </div>

        <div className="ce-steps">
          {states.map((s, idx) => (
            <div
              key={s.key}
              className={`ce-step${idx < currentIdx ? ' done' : idx === currentIdx ? ' current' : ''}`}
            >
              <span className="idx">{idx < currentIdx ? '✓' : idx + 1}</span>
              <span>{s.label}</span>
            </div>
          ))}
        </div>

        {(detail.transitions ?? []).map((t) => (
          <div className="ce-doc-row" key={`${t.source}-${t.target}`}>
            <div>
              <strong>{t.label}</strong>
              <div className="muted">
                {t.ok ? 'البوابة مستوفية وجاهزة للانتقال.' : t.reasons.join(' · ')}
              </div>
            </div>
            <button
              className={`btn ${t.ok ? 'primary' : 'outline'} small`}
              type="button"
              data-advance-target={t.target}
              disabled={localBusy}
              onClick={() => {
                if (t.target === 'APPROVED') {
                  onOpenApprove();
                } else if (t.target === 'INDEXED') {
                  onIndexActe();
                } else {
                  advanceMutation.mutate(t.target);
                }
              }}
            >
              {t.target === 'APPROVED'
                ? 'اعتماد النسخة الموقّعة'
                : t.target === 'INDEXED'
                  ? 'فهرسة العقد'
                  : 'تنفيذ الانتقال'}
            </button>
          </div>
        ))}
      </div>

      <div className="ce-grid-2" style={{ marginBottom: 14 }}>
        <div className="ce-card">
          <div className="ce-card-head">
            <h2>
              <DownloadIcon size={18} />
              <span>نسخة العمل الحالية (ملف محلي واحد)</span>
            </h2>
            <span
              className={`ce-tag ${
                wc.status === 'externally_modified'
                  ? 'bad'
                  : wc.up_to_date
                    ? 'ok'
                    : wc.downloaded
                      ? 'warn'
                      : ''
              }`}
            >
              {wc.status === 'externally_modified'
                ? 'معدّلة خارجيًا'
                : wc.status === 'missing'
                  ? 'مفقودة'
                  : wc.up_to_date
                    ? 'مطابقة للمسوّدة'
                    : wc.downloaded
                      ? 'منتهية بعد التعديل'
                      : 'غير مُنشأة'}
            </span>
          </div>
          <p className="explain">
            تُحفظ نسخة عمل واحدة ثابتة لكل عقد في مجلد مَتْن المحلي وتُحدَّث تلقائيًا دون إنشاء نسخ
            مكررة. أي تعديل خارجي في Word محمي ولا يُستبدل بصمت.
          </p>
          {wc.downloaded ? (
            <div
              className={`notice${wc.status === 'externally_modified' ? ' warm' : ''}`}
              style={{ marginTop: 10 }}
            >
              <div>
                <strong>الملف:</strong> {wc.filename || 'نسخة العمل.docx'}
                {wc.file_bytes ? ` · ${fmtBytes(wc.file_bytes)}` : ''}
              </div>
              {wc.abs_path ? (
                <div className="muted" style={{ wordBreak: 'break-all' }}>
                  <strong>المسار:</strong> <span className="mono">{wc.abs_path}</span>
                </div>
              ) : null}
              <div>
                بصمة نسخة العمل:{' '}
                <span className="mono">
                  {String(wc.working_copy_docx_sha || wc.downloaded_fingerprint || '').slice(0, 16)}
                  …
                </span>
              </div>
              {wc.last_generated_at || wc.working_copy_at ? (
                <div className="muted">
                  آخر تحديث: {shortDate(wc.last_generated_at || wc.working_copy_at)}
                </div>
              ) : null}
              {wc.reason ? <div style={{ marginTop: 6 }}>{wc.reason}</div> : null}
            </div>
          ) : (
            <div className="notice warm" style={{ marginTop: 10 }}>
              لم تُنشأ نسخة العمل للمراجعة بعد.
            </div>
          )}
          <div className="inline" style={{ marginTop: 12, gap: 8, flexWrap: 'wrap' }}>
            {draft && !isFrozen ? (
              <button
                className="btn primary small"
                type="button"
                id="lcWorkingCopyBtn"
                disabled={localBusy}
                onClick={onWorkingCopyAction}
              >
                <DownloadIcon size={15} />
                <span>{wc.downloaded ? 'تحديث نسخة العمل' : 'إنشاء نسخة العمل'}</span>
              </button>
            ) : null}
            {wc.exists_on_disk ? (
              <>
                <button
                  className="btn outline small"
                  type="button"
                  id="lcOpenWorkingCopyBtn"
                  onClick={() => openWcMutation.mutate()}
                >
                  فتح في Word
                </button>
                <button
                  className="btn outline small"
                  type="button"
                  id="lcRevealWorkingCopyBtn"
                  onClick={() => revealWcMutation.mutate()}
                >
                  فتح المجلد
                </button>
              </>
            ) : null}
          </div>
        </div>

        <div className="ce-card">
          <div className="ce-card-head">
            <h2>
              <DateIcon size={18} />
              <span>تواريخ الإمضاء المرتبة</span>
            </h2>
            <span className={`ce-tag ${signing.date ? 'ok' : 'warn'}`}>
              {signing.date || 'غير محدد'}
            </span>
          </div>
          <p className="explain">
            القاعدة النشطة: <strong>{signing.rule_label || 'آخر تاريخ إمضاء'}</strong>
            {signing.override_rule ? ' (مخصّص لهذا الملف)' : ' (افتراضي المكتب)'}.
          </p>
          {signingDates.length > 0 ? (
            signingDates.map((sd, idx) => (
              <div className="ce-doc-row" key={`${sd.signed_at}-${idx}`}>
                <div>
                  <strong>
                    {sd.seq ?? idx + 1}. {sd.signed_at}
                  </strong>
                  {sd.party_label ? ` — ${sd.party_label}` : ''}
                  {sd.note ? <div className="muted">{sd.note}</div> : null}
                </div>
                {sd.is_designated ? <span className="ce-tag ok">معيّن</span> : null}
              </div>
            ))
          ) : (
            <div className="muted">لا توجد تواريخ إمضاء مسجّلة بعد.</div>
          )}
          {!isFrozen ? (
            <div style={{ marginTop: 12 }}>
              <button
                className="btn outline small"
                type="button"
                id="lcSigningDatesBtn"
                onClick={onOpenSigningDates}
              >
                <DateIcon size={15} />
                <span>ترتيب وتعديل تواريخ الإمضاء</span>
              </button>
            </div>
          ) : null}
        </div>
      </div>

      <div className="ce-card">
        <div className="ce-card-head">
          <h2>
            <FolderIcon size={18} />
            <span>ملف الوثائق والمرفقات ({dc?.docs_enforced ? 'إلزامي قبل الفهرسة' : 'اختياري'})</span>
          </h2>
          <div className="inline" style={{ gap: 8, flexWrap: 'wrap' }}>
            <span className={`ce-tag ${dcCls}`} id="docsCompletenessTag">
              {dc?.label || 'لا توجد وثائق مرفقة'}
            </span>
            {dc?.docs_enforced ? (
              <span className={`ce-tag ${dc.blocking ? 'bad' : 'ok'}`}>
                {dc.blocking ? 'وثائق إلزامية ناقصة' : 'مكتمل للفهرسة'}
              </span>
            ) : null}
            <button
              className="btn outline small"
              type="button"
              id="btnToggleDocsComplete"
              disabled={localBusy}
              onClick={() => toggleDocsMutation.mutate(!dc?.user_confirmed)}
            >
              {dc?.user_confirmed ? 'إلغاء تأكيد الاكتمال' : 'تأكيد اكتمال الملف'}
            </button>
          </div>
        </div>

        <p className="explain" style={{ marginBottom: 10 }}>
          {dc?.docs_enforced
            ? 'تم تفعيل إلزامية الوثائق لهذا النوع من العقود من الإعدادات: لا يمنع بدء التحرير، لكنه يشترط إرفاق الوثائق الإلزامية قبل فهرسة العقد في السجل الرسمي.'
            : 'رفع الوثائق اختياري ولا يمنع بدء التحرير أو الاعتماد أو الفهرسة؛ يمكنك إضافة مرفق واحد أو عدة مرفقات في أي وقت.'}
        </p>

        {dc?.blocking && missingLabels.length > 0 ? (
          <div className="notice warm" style={{ marginBottom: 10 }}>
            وثائق إلزامية مطلوبة قبل الفهرسة: <strong>{missingLabels.join('، ')}</strong>
          </div>
        ) : null}

        {docs.length > 0 ? (
          docs.map((doc) => (
            <div className="ce-doc-row" key={doc.label}>
              <div>
                <strong>{doc.label}</strong>
                <div className="muted">
                  {doc.stored_uuid
                    ? `مرفق: ${doc.original_name || ''} (${fmtBytes(doc.bytes)})`
                    : `بلا مرفق حاليًا (${dc?.docs_enforced ? 'مطلوب قبل الفهرسة' : 'اختياري'})`}
                </div>
              </div>
              <div className="inline" style={{ gap: 6 }}>
                <span className={`ce-tag ${doc.stored_uuid ? 'ok' : ''}`}>
                  {doc.stored_uuid ? 'مرفق ببصمة' : 'غير مرفق'}
                </span>
                <button
                  className="btn outline small"
                  type="button"
                  data-attach-label={doc.label}
                  disabled={localBusy}
                  onClick={() => attachMutation.mutate(doc.label)}
                >
                  إرفاق ملف
                </button>
                {doc.stored_uuid ? (
                  <button
                    className="btn outline small redText"
                    type="button"
                    data-detach-label={doc.label}
                    disabled={localBusy}
                    onClick={() => detachMutation.mutate(doc.label)}
                  >
                    فصل
                  </button>
                ) : null}
              </div>
            </div>
          ))
        ) : (
          <div className="muted">
            لا توجد وثائق مرفقة لهذا الملف حاليًا — يمكنك البدء في التحرير مباشرة وإرفاق الوثائق
            لاحقًا عند الحاجة.
          </div>
        )}

        {!depot.is_indexed ? (
          <div
            className="ce-doc-row"
            style={{ marginTop: 12, borderTop: '1px solid var(--line)', paddingTop: 12 }}
          >
            <div>
              <strong>فهرسة العقد في السجل الرسمي</strong>
              <div className="muted">
                {depot.is_approved
                  ? dc?.blocking
                    ? 'المسوّدة معتمدة لكن الفهرسة مقيّدة لحين استكمال الوثائق الإلزامية لهذا النوع.'
                    : 'المسوّدة معتمدة وموقّعة — جاهز لتعيين رقم الفهرس وتاريخ العقد.'
                  : 'مقفل حتى اعتماد المسوّدة وتوقيعها أولًا (قاعدة العمل: الاعتماد قبل الفهرسة).'}
              </div>
            </div>
            <button
              className={`btn ${depot.is_approved && !dc?.blocking ? 'primary' : 'outline'} small`}
              type="button"
              id="lcIndexBtn"
              disabled={!depot.is_approved || localBusy}
              title={!depot.is_approved ? 'اعتمد المسوّدة أولًا' : undefined}
              onClick={onIndexActe}
            >
              فهرسة العقد في السجل
            </button>
          </div>
        ) : (
          <div className="notice" style={{ marginTop: 12 }}>
            تمت فهرسة العقد برقم{' '}
            <bdi dir="ltr">
              <strong>{detail.acte?.repertoire || ''}</strong>
            </bdi>{' '}
            بتاريخ {detail.acte?.act_date || ''}.
          </div>
        )}
      </div>

      <div className="ce-card">
        <div className="ce-card-head">
          <h2>
            <DownloadIcon size={18} />
            <span>الملفات المُولَّدة والتصدير الرسمي (Word / PDF)</span>
          </h2>
          {exportTemplates.length > 0 && canExportOfficial ? (
            <div className="inline" style={{ gap: 8 }}>
              <select
                id="lcExportTpl"
                aria-label="اختر قالب التصدير الرسمي"
                value={tplValue}
                onChange={(event) => setSelectedExportTpl(event.target.value)}
                style={{ height: 34, padding: '0 10px', fontSize: 13 }}
              >
                {exportTemplates.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label}
                  </option>
                ))}
              </select>
              <button
                className="btn primary small"
                type="button"
                id="lcExportBtn"
                disabled={localBusy || !tplValue}
                onClick={() => exportDocxMutation.mutate(tplValue)}
              >
                توليد وحفظ
              </button>
              <button className="btn outline small" type="button" onClick={onOpenExport}>
                خيارات التصدير
              </button>
            </div>
          ) : (
            <span className="muted">
              {depot.is_approved
                ? 'فهرس العقد في السجل أولًا لفتح التصدير الرسمي.'
                : 'يتاح التصدير الرسمي بعد الاعتماد والفهرسة.'}
            </span>
          )}
        </div>

        {licenseBlocked ? (
          <div
            className="notice warm"
            style={{
              marginBottom: 10,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 10,
              flexWrap: 'wrap',
            }}
          >
            <span>
              التصدير الرسمي وإصدار PDF ووصولات التسليم وحزم الأرشيف مقيّدة حتى تفعيل ترخيص هذا
              الجهاز.
            </span>
            <button
              className="btn outline small"
              type="button"
              id="lcGoLicenseSettings"
              onClick={onGoLicenseSettings}
            >
              تفعيل الترخيص من الإعدادات
            </button>
          </div>
        ) : null}

        {officialFiles.length > 0 ? (
          officialFiles.map((f) => (
            <div className="ce-doc-row" key={f.id}>
              <div>
                <div className="inline" style={{ gap: 6 }}>
                  <strong>{f.original_name || f.doc_type}</strong>
                  <span className="ce-tag ok">أصل رسمي</span>
                </div>
                <div className="muted">
                  <span className="mono">{String(f.sha256 || '').slice(0, 18)}…</span> ·{' '}
                  {fmtBytes(f.bytes)}
                </div>
              </div>
              <div className="inline" style={{ gap: 6 }}>
                {!String(f.doc_type || '').endsWith('_pdf') ? (
                  <button
                    className="btn outline small"
                    type="button"
                    data-export-pdf={f.id}
                    disabled={localBusy}
                    onClick={() => exportPdfMutation.mutate(f.id)}
                  >
                    PDF
                  </button>
                ) : null}
                <button
                  className="btn outline small"
                  type="button"
                  data-download-file={f.id}
                  disabled={localBusy}
                  onClick={() => downloadFileMutation.mutate(f.id)}
                >
                  <DownloadIcon size={14} />
                  <span>استخراج</span>
                </button>
              </div>
            </div>
          ))
        ) : (
          <div className="muted">لا توجد أصول رسمية مُصدَّرة بعد.</div>
        )}
      </div>

      <div className="ce-card">
        <div className="ce-card-head">
          <h2>
            <LinkIcon size={18} />
            <span>التسجيل · الشهر · التسليم · الأرشيف</span>
          </h2>
        </div>

        <div className="ce-doc-row">
          <div>
            <strong>التسجيل</strong>
            <div className="muted">
              {regs.length > 0
                ? regs
                    .map((r) => `${r.ref_no} (${shortDate(r.ref_date)}) — ${r.office_name || ''}`)
                    .join(' | ')
                : 'لم يُسجَّل بعد'}
            </div>
          </div>
          {detail.acte ? (
            <button
              className="btn outline small"
              type="button"
              id="lcRegBtn"
              onClick={() => onOpenIntegration('registration')}
            >
              تسجيل مرجع
            </button>
          ) : null}
        </div>

        <div className="ce-doc-row">
          <div>
            <strong>الشهر العقاري</strong>
            <div className="muted">
              {pubs.length > 0
                ? pubs
                    .map((r) => `${r.ref_no} (${shortDate(r.ref_date)}) — ${r.office_name || ''}`)
                    .join(' | ')
                : 'لم يُسجَّل بعد'}
            </div>
          </div>
          {detail.acte ? (
            <button
              className="btn outline small"
              type="button"
              id="lcPubBtn"
              onClick={() => onOpenIntegration('publication')}
            >
              تسجيل الشهر
            </button>
          ) : null}
        </div>

        <div className="ce-doc-row">
          <div>
            <strong>التسليم ووصولات التسليم المرقّمة</strong>
            {deliveries.length > 0 ? (
              deliveries.map((d) => (
                <div
                  key={d.id}
                  className="inline"
                  style={{ gap: 8, marginTop: 6, flexWrap: 'wrap' }}
                >
                  <span className="muted">
                    {d.doc_kind} ← {d.recipient} ({shortDate(d.delivered_at)})
                  </span>
                  <button
                    className="btn ghost small"
                    type="button"
                    data-receipt-docx={d.id}
                    disabled={localBusy}
                    onClick={() => receiptMutation.mutate({ deliveryId: d.id, asPdf: false })}
                  >
                    وصل DOCX
                  </button>
                  <button
                    className="btn ghost small"
                    type="button"
                    data-receipt-pdf={d.id}
                    disabled={localBusy}
                    onClick={() => receiptMutation.mutate({ deliveryId: d.id, asPdf: true })}
                  >
                    وصل PDF
                  </button>
                  <button
                    className="btn ghost small"
                    type="button"
                    data-receipt-hist={d.id}
                    onClick={() => onOpenReceiptHistory(d.id)}
                  >
                    الطبعات
                  </button>
                </div>
              ))
            ) : (
              <div className="muted">لم يُسجَّل تسليم بعد</div>
            )}
          </div>
          {detail.acte ? (
            <button
              className="btn outline small"
              type="button"
              id="lcDelivBtn"
              onClick={onOpenDelivery}
            >
              تسجيل تسليم
            </button>
          ) : null}
        </div>

        <div className="ce-doc-row">
          <div>
            <strong>حزمة الأرشيف</strong>
            <div className="muted">
              {archives.length > 0 ? `مؤرشف (${archives.length} حزمة)` : 'لم تُنشأ حزمة أرشيف'}
            </div>
          </div>
          {detail.acte ? (
            <button
              className="btn outline small"
              type="button"
              id="lcArchBtn"
              disabled={localBusy}
              onClick={() => archiveMutation.mutate()}
            >
              إنشاء حزمة أرشيف
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
