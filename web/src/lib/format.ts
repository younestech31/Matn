/**
 * Pure presentation formatters matching web/js/ui.js verbatim.
 */
export function fmtMoney(value?: number | string | null): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0';
  return num.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

export function fmtBytes(bytes?: number | string | null): string {
  const n = Number(bytes ?? 0);
  if (!Number.isFinite(n) || n < 0) return '0 B';
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

export function shortDate(value?: string | null): string {
  return value ? String(value).slice(0, 10) : '—';
}

const OK_STATES = new Set([
  'APPROVED',
  'EXPORTED',
  'REGISTERED',
  'PUBLISHED',
  'DELIVERED',
  'ARCHIVED',
]);

export function stateTagClass(key: string): string {
  if (OK_STATES.has(key)) return 'ok';
  if (key === 'DRAFTED' || key === 'INDEXED') return 'warn';
  return '';
}


/** Return YYYY-MM-DD using the host's local calendar date (not UTC). */
export function localDateInputValue(date: Date = new Date()): string {
  const year = String(date.getFullYear()).padStart(4, '0');
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
