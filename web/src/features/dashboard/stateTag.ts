const OK_STATES = new Set([
  'APPROVED',
  'EXPORTED',
  'REGISTERED',
  'PUBLISHED',
  'DELIVERED',
  'ARCHIVED',
]);

/**
 * Pure presentation helper matching MatnUI.stateTagClass in web/js/state.js.
 */
export function stateTagClass(stateKey: string): '' | 'ok' | 'warn' {
  if (OK_STATES.has(stateKey)) return 'ok';
  if (stateKey === 'DRAFTED' || stateKey === 'INDEXED') return 'warn';
  return '';
}
