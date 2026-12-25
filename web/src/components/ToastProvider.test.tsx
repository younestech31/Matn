import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider, useToast } from './ToastProvider';

function ToastTrigger() {
  const showToast = useToast();
  return (
    <div>
      <button type="button" onClick={() => showToast('تم الحفظ بنجاح', 'ok')}>
        نجاح
      </button>
      <button type="button" onClick={() => showToast('تعذّر الحفظ', 'error')}>
        خطأ
      </button>
      <button type="button" onClick={() => showToast('تم إنشاء الملف', 'ok')}>
        إشعار آخر
      </button>
    </div>
  );
}

describe('global popup notifications', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('shows success and error popups, then dismisses them automatically', () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <ToastTrigger />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'نجاح' }));
    expect(screen.getByRole('status').textContent).toContain('تم الحفظ بنجاح');

    fireEvent.click(screen.getByRole('button', { name: 'خطأ' }));
    expect(screen.getByRole('alert').textContent).toContain('تعذّر الحفظ');

    act(() => {
      vi.advanceTimersByTime(2500);
    });
    expect(screen.queryByText('تم الحفظ بنجاح')).toBeNull();
    expect(screen.getByRole('alert').textContent).toContain('تعذّر الحفظ');

    act(() => {
      vi.advanceTimersByTime(1700);
    });
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('keeps at most two recent popups visible', () => {
    vi.useFakeTimers();
    render(
      <ToastProvider>
        <ToastTrigger />
      </ToastProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'نجاح' }));
    fireEvent.click(screen.getByRole('button', { name: 'إشعار آخر' }));

    expect(screen.getAllByRole('status')).toHaveLength(2);
    expect(screen.getByText('تم الحفظ بنجاح')).toBeTruthy();
    expect(screen.getByText('تم إنشاء الملف')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'خطأ' }));
    expect(screen.getAllByRole('alert')).toHaveLength(1);
    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.queryByText('تم الحفظ بنجاح')).toBeNull();
  });
});
