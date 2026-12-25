import { describe, expect, it } from 'vitest';
import { localDateInputValue } from './format';

describe('localDateInputValue', () => {
  it('formats the local calendar fields rather than the UTC date', () => {
    const localMidnight = {
      getFullYear: () => 2026,
      getMonth: () => 11,
      getDate: () => 25,
    } as Date;

    expect(localDateInputValue(localMidnight)).toBe('2026-12-25');
  });

  it('pads month and day for HTML date inputs', () => {
    const singleDigitDate = {
      getFullYear: () => 2026,
      getMonth: () => 0,
      getDate: () => 5,
    } as Date;

    expect(localDateInputValue(singleDigitDate)).toBe('2026-01-05');
  });
});
