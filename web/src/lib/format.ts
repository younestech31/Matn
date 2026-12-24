/**
 * Pure presentation formatters matching web/js/ui.js verbatim.
 */
export function fmtMoney(value?: number | string | null): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0';
  return num.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

export function shortDate(value?: string | null): string {
  return value ? String(value).slice(0, 10) : '—';
}
