import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import type { CeClauseLibraryRow, CeDepotDetailResponse } from '../../../api/ceTypes';
import { getErrorMessage } from '../../../api/errors';
import { useCeApi } from '../../../app/AppProviders';
import { CloseIcon, ListIcon } from '../../../components/Icons';
import { useDialogFocusTrap } from '../../../components/dialogs/useDialogFocusTrap';

interface ClauseLibraryDialogProps {
  open: boolean;
  depotId: number;
  isFrozen: boolean;
  onClose: () => void;
  onApplied: (view: CeDepotDetailResponse, message: string) => void;
}

export function ClauseLibraryDialog({
  open,
  depotId,
  isFrozen,
  onClose,
  onApplied,
}: ClauseLibraryDialogProps) {
  const api = useCeApi();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const [query, setQuery] = useState('');
  const [modalError, setModalError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setModalError(null);
  }, [open]);

  const clausesQuery = useQuery({
    queryKey: ['ce', 'search_clauses', query],
    queryFn: () => api.searchClauses(query, 40),
    enabled: open,
    placeholderData: (prev) => prev,
  });

  const addClauseMutation = useMutation({
    mutationFn: (row: CeClauseLibraryRow) =>
      api.clauseAdd({
        depot_id: depotId,
        title: row.title,
        body: row.body,
      }),
    onSuccess: (view) => {
      onApplied(view, 'تم إدراج البند في العقد');
      onClose();
    },
    onError: (err) => setModalError(getErrorMessage(err, 'تعذّر إدراج البند')),
  });

  useDialogFocusTrap({
    open,
    dialogRef,
    busy: addClauseMutation.isPending,
    onClose,
    initialFocusRef: searchInputRef,
  });

  if (!open) return null;

  const rows = clausesQuery.data?.rows ?? [];

  return (
    <div
      className="matn-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget && !addClauseMutation.isPending) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="matn-modal matn-modal-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="matn-clause-lib-title"
        tabIndex={-1}
      >
        <div className="matn-modal-head">
          <h2 id="matn-clause-lib-title">
            <ListIcon size={18} />
            <span>مكتبة البنود القابلة لإعادة الاستخدام</span>
          </h2>
          <button
            className="btn ghost small"
            type="button"
            onClick={onClose}
            disabled={addClauseMutation.isPending}
            aria-label="إغلاق النافذة"
          >
            <CloseIcon size={16} />
          </button>
        </div>

        <div className="matn-modal-body">
          <input
            ref={searchInputRef}
            type="search"
            id="clLibSearch"
            aria-label="بحث في مكتبة البنود"
            placeholder="ابحث في البنود السابقة…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            disabled={addClauseMutation.isPending}
            style={{ width: '100%', height: 38, padding: '0 12px', marginBottom: 12 }}
          />

          {modalError ? (
            <div className="notice warm matn-followup-notice" role="alert">
              {modalError}
            </div>
          ) : null}

          {clausesQuery.isError ? (
            <div className="notice warm" role="alert">
              {getErrorMessage(clausesQuery.error, 'تعذّر البحث في مكتبة البنود')}
            </div>
          ) : clausesQuery.isPending && !clausesQuery.data ? (
            <p className="muted" aria-busy="true">
              جارٍ تحميل مكتبة البنود...
            </p>
          ) : rows.length > 0 ? (
            <div id="clLibList" className="stack">
              {rows.map((row, idx) => (
                <div className="rowitem" key={`${row.title}-${idx}`}>
                  <div className="itemText">
                    <b>{row.title || 'بند'}</b>
                    <small>{String(row.body || '').slice(0, 140)}…</small>
                  </div>
                  {!isFrozen ? (
                    <button
                      className="btn ghost small"
                      type="button"
                      data-add-lib-idx={idx}
                      disabled={addClauseMutation.isPending}
                      onClick={() => addClauseMutation.mutate(row)}
                    >
                      إدراج
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          ) : (
            <div className="muted" style={{ padding: 14 }}>
              لا توجد بنود مطابقة.
            </div>
          )}
        </div>

        <div className="matn-modal-foot">
          <button
            className="btn outline"
            type="button"
            onClick={onClose}
            disabled={addClauseMutation.isPending}
          >
            إغلاق
          </button>
        </div>
      </div>
    </div>
  );
}
