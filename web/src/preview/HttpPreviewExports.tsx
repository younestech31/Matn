/**
 * HTTP preview exports panel — PREVIEW / TESTING ONLY.
 *
 * This module is strictly disabled in the production desktop build
 * (PySide6 + QWebChannel, where `api.adapter.isQt()` is true). It lets users
 * inspecting Matn inside a browser trigger direct browser downloads of working
 * copies and staged exports using one-time server tokens, with a fresh manual
 * link fallback if a sandboxed iframe ever blocks direct download.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  invokeBrowserDownload,
  type PreviewExportItem,
  type ReadyPreviewDownload,
} from '../api/bridge';
import { getErrorMessage } from '../api/errors';
import { useCeApi } from '../app/AppProviders';
import { CloseIcon, CopyIcon, DownloadIcon, FolderIcon } from '../components/Icons';
import { fmtBytes, shortDate } from '../lib/format';

function toAbsoluteDownloadUrl(relUrl: string): string {
  if (/^https?:\/\//i.test(relUrl)) return relUrl;
  if (typeof window !== 'undefined' && window.location?.origin) {
    return `${window.location.origin}${relUrl}`;
  }
  return relUrl;
}

function normalizeStagedRel(stagedRel: string): string {
  return stagedRel.replace(/^downloads[\\/]+/, '');
}

interface HttpPreviewExportsProps {
  enabled: boolean;
}

export function HttpPreviewExports({ enabled }: HttpPreviewExportsProps) {
  const api = useCeApi();
  const isHttpPreview = enabled && !api.adapter.isQt();

  const [open, setOpen] = useState(false);
  const [readyLinks, setReadyLinks] = useState<ReadyPreviewDownload[]>([]);
  const [usedIds, setUsedIds] = useState<string[]>([]);
  const [exportsList, setExportsList] = useState<PreviewExportItem[]>([]);
  const [loadingList, setLoadingList] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [manualById, setManualById] = useState<Record<string, { url: string; filename: string }>>(
    {},
  );
  const [copiedId, setCopiedId] = useState<string | null>(null);

  async function copyDownloadUrl(id: string, relUrl: string) {
    const absUrl = toAbsoluteDownloadUrl(relUrl);
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(absUrl);
        setCopiedId(id);
        return;
      }
    } catch {
      /* ignore clipboard denial inside sandboxed iframe */
    }
    setCopiedId(id);
  }

  const loadExports = useCallback(async () => {
    if (!isHttpPreview || !api.adapter.listPreviewExports) return;
    setLoadingList(true);
    setListError(null);
    try {
      const items = await api.adapter.listPreviewExports();
      setExportsList(items);
    } catch (err) {
      setListError(getErrorMessage(err, 'تعذّر جلب قائمة ملفات المعاينة'));
    } finally {
      setLoadingList(false);
    }
  }, [api.adapter, isHttpPreview]);

  useEffect(() => {
    if (!isHttpPreview || !api.adapter.subscribePreviewDownloads) return undefined;
    return api.adapter.subscribePreviewDownloads((item) => {
      setReadyLinks((prev) => [item, ...prev.filter((p) => p.id !== item.id)].slice(0, 8));
      if (item.autoTriggered) {
        setStatusMessage(`تم بدء تنزيل ${item.filename}`);
      }
      setOpen(true);
      void loadExports();
    });
  }, [api.adapter, isHttpPreview, loadExports]);

  useEffect(() => {
    if (!isHttpPreview || !open) return;
    void loadExports();
  }, [isHttpPreview, open, loadExports]);

  if (!isHttpPreview) return null;

  const pendingCount = readyLinks.filter((r) => !r.autoTriggered && !usedIds.includes(r.id)).length;

  async function handleDirectDownload(
    id: string,
    kind: PreviewExportItem['kind'],
    rel: string,
  ) {
    if (!api.adapter.preparePreviewExport) return;
    setBusyId(id);
    setListError(null);
    setStatusMessage(null);
    try {
      const prepared = await api.adapter.preparePreviewExport(kind, rel);
      if (prepared) {
        invokeBrowserDownload(prepared.url, prepared.filename);
        setStatusMessage(`تم بدء تنزيل ${prepared.filename}`);
      }
    } catch (err) {
      setListError(getErrorMessage(err, 'تعذّر تنزيل الملف'));
    } finally {
      setBusyId(null);
    }
  }

  async function handlePrepareManualLink(
    id: string,
    kind: PreviewExportItem['kind'],
    rel: string,
  ) {
    if (!api.adapter.preparePreviewExport) return;
    setBusyId(id);
    setListError(null);
    try {
      const prepared = await api.adapter.preparePreviewExport(kind, rel);
      if (prepared) {
        setManualById((prev) => ({ ...prev, [id]: prepared }));
        setCopiedId(null);
      }
    } catch (err) {
      setListError(getErrorMessage(err, 'تعذّر تجهيز رابط التنزيل'));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="matn-preview-exports-wrap">
      <button
        type="button"
        id="httpPreviewExportsBtn"
        className="btn outline small matn-preview-exports-trigger"
        aria-expanded={open}
        aria-controls="httpPreviewExportsPanel"
        onClick={() => setOpen((prev) => !prev)}
      >
        <FolderIcon size={14} />
        <span>ملفات المعاينة (HTTP)</span>
        {pendingCount > 0 ? <span className="ce-tag ok">{pendingCount}</span> : null}
      </button>

      {open ? (
        <aside
          id="httpPreviewExportsPanel"
          className="matn-preview-exports-panel"
          role="region"
          aria-label="ملفات المعاينة المُصدَّرة — وضع HTTP فقط"
        >
          <div className="matn-preview-exports-head">
            <div>
              <strong>ملفات المعاينة المُصدَّرة</strong>
              <span className="ce-tag warn">وضع المعاينة HTTP فقط</span>
            </div>
            <div className="inline" style={{ gap: 6 }}>
              <button
                type="button"
                className="btn ghost small"
                disabled={loadingList}
                onClick={() => void loadExports()}
              >
                {loadingList ? 'جارٍ التحديث...' : 'تحديث'}
              </button>
              <button
                type="button"
                className="btn ghost small"
                aria-label="إغلاق لوحة ملفات المعاينة"
                onClick={() => setOpen(false)}
              >
                <CloseIcon size={15} />
              </button>
            </div>
          </div>

          <p className="matn-preview-exports-note">
            هذه الأداة مخصّصة لتنزيل الملفات مباشرة عبر المتصفح في بيئة المعاينة (HTTP) ولا تظهر في
            نسخة سطح المكتب النهائية (Windows / QWebChannel). إذا منع إطار المعاينة التنزيل
            المباشر، اضغط «رابط يدوي» للحصول على رابط صالح لمرة واحدة ولمدة 5 دقائق.
          </p>

          {listError ? (
            <div className="notice warm" role="alert">
              {listError}
            </div>
          ) : null}

          {statusMessage ? (
            <div className="notice ok" role="status">
              {statusMessage}
            </div>
          ) : null}

          {readyLinks.length > 0 ? (
            <section className="matn-preview-exports-sec" aria-label="التنزيلات الأخيرة">
              <h3>التنزيلات الأخيرة</h3>
              <ul className="matn-preview-exports-list">
                {readyLinks.map((item) => {
                  const used = usedIds.includes(item.id);
                  const manual = manualById[item.id];
                  const normalizedRel = item.stagedRel ? normalizeStagedRel(item.stagedRel) : '';
                  const isBusy = busyId === item.id;
                  const manualAbsUrl = manual ? toAbsoluteDownloadUrl(manual.url) : '';
                  return (
                    <li key={item.id} className="matn-preview-exports-row matn-preview-exports-row-col">
                      <div className="matn-preview-exports-row-top">
                        <div className="matn-preview-exports-meta">
                          <span className="matn-preview-exports-name" title={item.filename}>
                            {item.filename}
                          </span>
                          <span className="muted">
                            {item.autoTriggered
                              ? 'تم استدعاء تنزيل المتصفح مباشرة'
                              : used
                                ? 'تم فتح الرابط'
                                : 'رابط جاهز للتنزيل'}
                          </span>
                        </div>
                        <div className="inline" style={{ gap: 6 }}>
                          {item.autoTriggered && normalizedRel ? (
                            <>
                              <button
                                type="button"
                                className="btn primary small"
                                disabled={isBusy}
                                onClick={() =>
                                  void handleDirectDownload(
                                    item.id,
                                    'staged_download',
                                    normalizedRel,
                                  )
                                }
                              >
                                <DownloadIcon size={14} />
                                <span>{isBusy ? 'جارٍ...' : 'تنزيل مرة أخرى'}</span>
                              </button>
                              <button
                                type="button"
                                className="btn outline small"
                                disabled={isBusy}
                                onClick={() =>
                                  void handlePrepareManualLink(
                                    item.id,
                                    'staged_download',
                                    normalizedRel,
                                  )
                                }
                              >
                                رابط يدوي
                              </button>
                            </>
                          ) : (
                            <>
                              {used ? null : (
                                <a
                                  className="btn primary small"
                                  href={item.url}
                                  download={item.filename}
                                  onClick={() =>
                                    setUsedIds((prev) =>
                                      prev.includes(item.id) ? prev : [...prev, item.id],
                                    )
                                  }
                                >
                                  <DownloadIcon size={14} />
                                  <span>تنزيل الآن</span>
                                </a>
                              )}
                              <button
                                type="button"
                                className="btn outline small"
                                onClick={() => void copyDownloadUrl(item.id, item.url)}
                              >
                                <CopyIcon size={13} />
                                <span>{copiedId === item.id ? 'نُسخ' : 'نسخ الرابط'}</span>
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                      {manual ? (
                        <div className="matn-preview-exports-manual">
                          <div className="inline" style={{ gap: 6, flexWrap: 'wrap' }}>
                            <a
                              className="btn outline small"
                              href={manual.url}
                              download={manual.filename}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              <DownloadIcon size={13} />
                              <span>فتح الرابط</span>
                            </a>
                            <button
                              type="button"
                              className="btn outline small"
                              onClick={() => void copyDownloadUrl(item.id, manual.url)}
                            >
                              <CopyIcon size={13} />
                              <span>{copiedId === item.id ? 'نُسخ' : 'نسخ الرابط'}</span>
                            </button>
                          </div>
                          <input
                            type="text"
                            readOnly
                            dir="ltr"
                            aria-label={`رابط تنزيل ${manual.filename}`}
                            className="matn-preview-exports-url"
                            value={manualAbsUrl}
                            onFocus={(e) => e.currentTarget.select()}
                          />
                        </div>
                      ) : !item.autoTriggered ? (
                        <input
                          type="text"
                          readOnly
                          dir="ltr"
                          aria-label={`رابط تنزيل ${item.filename}`}
                          className="matn-preview-exports-url"
                          value={toAbsoluteDownloadUrl(item.url)}
                          onFocus={(e) => e.currentTarget.select()}
                        />
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : null}

          <section className="matn-preview-exports-sec" aria-label="الملفات المتاحة على قرص المعاينة">
            <h3>الملفات المُصدَّرة على قرص المعاينة</h3>
            {loadingList && exportsList.length === 0 ? (
              <p className="muted">جارٍ قراءة الملفات...</p>
            ) : exportsList.length === 0 ? (
              <p className="muted">
                لا توجد ملفات مُصدَّرة بعد. احفظ نسخة عمل أو صدّر مستندًا ليظهر هنا.
              </p>
            ) : (
              <ul className="matn-preview-exports-list">
                {exportsList.map((item) => {
                  const manual = manualById[item.id];
                  const isBusy = busyId === item.id;
                  const manualAbsUrl = manual ? toAbsoluteDownloadUrl(manual.url) : '';
                  return (
                    <li key={item.id} className="matn-preview-exports-row matn-preview-exports-row-col">
                      <div className="matn-preview-exports-row-top">
                        <div className="matn-preview-exports-meta">
                          <span className="matn-preview-exports-name" title={item.rel}>
                            {item.filename}
                          </span>
                          <span className="muted">
                            {item.kind === 'working_copy' ? 'نسخة عمل' : 'ملف مرحّل'} ·{' '}
                            {fmtBytes(item.size)} · {shortDate(item.mtime)}
                          </span>
                        </div>
                        <div className="inline" style={{ gap: 6 }}>
                          <button
                            type="button"
                            className="btn primary small"
                            disabled={isBusy}
                            onClick={() => void handleDirectDownload(item.id, item.kind, item.rel)}
                          >
                            <DownloadIcon size={14} />
                            <span>{isBusy ? 'جارٍ...' : 'تنزيل'}</span>
                          </button>
                          <button
                            type="button"
                            className="btn outline small"
                            disabled={isBusy}
                            onClick={() =>
                              void handlePrepareManualLink(item.id, item.kind, item.rel)
                            }
                          >
                            رابط يدوي
                          </button>
                        </div>
                      </div>
                      {manual ? (
                        <div className="matn-preview-exports-manual">
                          <div className="inline" style={{ gap: 6, flexWrap: 'wrap' }}>
                            <a
                              className="btn outline small"
                              href={manual.url}
                              download={manual.filename}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              <DownloadIcon size={13} />
                              <span>فتح الرابط</span>
                            </a>
                            <button
                              type="button"
                              className="btn outline small"
                              onClick={() => void copyDownloadUrl(item.id, manual.url)}
                            >
                              <CopyIcon size={13} />
                              <span>{copiedId === item.id ? 'نُسخ' : 'نسخ الرابط'}</span>
                            </button>
                          </div>
                          <input
                            type="text"
                            readOnly
                            dir="ltr"
                            aria-label={`رابط تنزيل ${manual.filename}`}
                            className="matn-preview-exports-url"
                            value={manualAbsUrl}
                            onFocus={(e) => e.currentTarget.select()}
                          />
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </aside>
      ) : null}
    </div>
  );
}
