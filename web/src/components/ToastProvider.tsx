import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { CheckCircleIcon, WarnIcon } from './Icons';

export type ToastKind = 'ok' | 'error';
export type ShowToast = (message: string, kind?: ToastKind) => void;

interface ToastEntry {
  id: number;
  message: string;
  kind: ToastKind;
}

const ToastContext = createContext<ShowToast | null>(null);

/** Shared, short-lived notifications matching the original Vanilla toaster. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastEntry[]>([]);
  const nextId = useRef(0);
  const timers = useRef(new Map<number, number>());

  const showToast = useCallback<ShowToast>((message, kind = 'ok') => {
    const cleanMessage = String(message ?? '').trim();
    if (!cleanMessage) return;

    const id = ++nextId.current;
    setToasts((current) => [...current.slice(-1), { id, message: cleanMessage, kind }]);

    const timer = window.setTimeout(() => {
      timers.current.delete(id);
      setToasts((current) => current.filter((toast) => toast.id !== id));
    }, kind === 'error' ? 4200 : 2500);
    timers.current.set(id, timer);
  }, []);

  useEffect(() => {
    return () => {
      for (const timer of timers.current.values()) {
        window.clearTimeout(timer);
      }
      timers.current.clear();
    };
  }, []);

  return (
    <ToastContext.Provider value={showToast}>
      {children}
      <div id="toaster" aria-live="polite" aria-relevant="additions" aria-atomic="false">
        {toasts.map((toast) => (
          <div
            className={toast.kind === 'error' ? 'toast error' : 'toast'}
            key={toast.id}
            role={toast.kind === 'error' ? 'alert' : 'status'}
          >
            {toast.kind === 'error' ? <WarnIcon size={17} /> : <CheckCircleIcon size={17} />}
            <span>{toast.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ShowToast {
  const showToast = useContext(ToastContext);
  if (!showToast) {
    throw new Error('useToast must be used inside AppProviders');
  }
  return showToast;
}
