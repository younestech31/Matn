import { useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { ceQueryKeys } from '../api/ceApi';
import { getErrorMessage } from '../api/errors';
import { useAppState } from '../state/appState';
import { useSession } from '../state/sessionState';
import { useCeApi } from './AppProviders';
import { MAIN_NAV_ITEMS } from './navigation';

function AuthGateCard({
  mode,
  onSubmitPasscode,
}: {
  mode: 'needs_setup' | 'needs_login';
  onSubmitPasscode: (passcode: string) => Promise<void>;
}) {
  const [passcode, setPasscode] = useState('');
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    setBusy(true);
    try {
      await onSubmitPasscode(passcode);
      setPasscode('');
    } catch (err) {
      setFormError(getErrorMessage(err, 'تعذّر التحقق من كلمة المرور'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="ce-card matn-shell-card" aria-label="مصادقة الجلسة المحلية">
      <div className="ce-card-head">
        <h2>{mode === 'needs_setup' ? 'إعداد كلمة المرور المحلية' : 'تسجيل الدخول للمعاينة المحلية'}</h2>
      </div>
      <p className="explain">
        {mode === 'needs_setup'
          ? 'تُستخدم كلمة المرور لحماية جلسة HTTP المحلية فقط. سطح المكتب عبر QWebChannel لا يتطلبها.'
          : 'أدخل كلمة المرور المحلية للاتصال بمحرك Python عبر جسر HTTP.'}
      </p>
      <form onSubmit={handleSubmit}>
        <label className="formlabel" htmlFor="matn-passcode-input">
          كلمة المرور
          <input
            id="matn-passcode-input"
            type="password"
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            autoComplete={mode === 'needs_setup' ? 'new-password' : 'current-password'}
            required
          />
        </label>
        {formError ? <div className="notice warm">{formError}</div> : null}
        <div style={{ marginTop: 12 }}>
          <button className="btn primary" type="submit" disabled={busy}>
            {busy ? 'جارٍ التحقق...' : mode === 'needs_setup' ? 'حفظ والدخول' : 'دخول'}
          </button>
        </div>
      </form>
    </section>
  );
}

/**
 * Phase 1 foundational React shell.
 * Intentionally does NOT replace Dashboard, Reception, Editor, Models, or Settings yet.
 */
export function AppShell() {
  const api = useCeApi();
  const { state, dispatch } = useAppState();
  const session = useSession();

  const metaQuery = useQuery({
    queryKey: ceQueryKeys.meta(),
    queryFn: () => api.meta(),
    enabled: session.phase === 'ready',
  });

  const activeNav = MAIN_NAV_ITEMS.find((item) => item.key === state.activeScreen);
  const license = metaQuery.data?.license;
  const isReady = session.phase === 'ready' && metaQuery.isSuccess;

  return (
    <div id="workbench" data-app-ready={isReady ? 'true' : 'false'}>
      <header className="top">
        <div className="brand" aria-label="مَتْن">
          <svg width="38" height="38" viewBox="0 0 44 44" aria-hidden="true">
            <rect width="44" height="44" rx="12" fill="#10654f" />
            <path d="m22 6 12 15-6.5 10h-11L10 21z" fill="#f7fbf6" />
            <path d="M22 6v14" stroke="#10654f" strokeWidth="2" />
            <circle cx="22" cy="21" r="3.1" fill="#10654f" />
            <path d="M16 35h12" stroke="#e3bc7d" strokeWidth="2.7" strokeLinecap="round" />
          </svg>
          <span>مَتْن</span>
        </div>
        <span className="divider brand-sep" />
        <nav className="ce-nav" aria-label="الشاشات الرئيسية">
          {MAIN_NAV_ITEMS.map((item) => (
            <button
              key={item.key}
              type="button"
              className={state.activeScreen === item.key ? 'on' : undefined}
              onClick={() => dispatch({ type: 'navigate', screen: item.key })}
            >
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="top-actions">
          <span className="ce-mode-note">{api.adapter.transportLabel()}</span>
          {!api.adapter.isQt() && session.phase === 'ready' ? (
            <button className="btn outline small" type="button" onClick={() => void session.logout()}>
              قفل الجلسة
            </button>
          ) : null}
        </div>
      </header>

      <main className="matn-shell-main">
        {session.phase === 'checking' ? (
          <section className="ce-card matn-shell-card" aria-busy="true">
            <p className="muted">جارٍ التحقق من قناة الاتصال بمحرك Python...</p>
          </section>
        ) : null}

        {session.phase === 'error' ? (
          <section className="ce-card matn-shell-card" role="alert">
            <div className="notice warm">{session.error || 'تعذّر التحقق من الجلسة'}</div>
            <button className="btn outline small" type="button" onClick={() => void session.refreshSession()}>
              إعادة المحاولة
            </button>
          </section>
        ) : null}

        {session.phase === 'needs_setup' ? (
          <AuthGateCard mode="needs_setup" onSubmitPasscode={session.setupPasscode} />
        ) : null}

        {session.phase === 'needs_login' ? (
          <AuthGateCard mode="needs_login" onSubmitPasscode={session.loginPasscode} />
        ) : null}

        {session.phase === 'ready' ? (
          <section className="ce-card matn-shell-card" aria-label="حالة هيكل React التأسيسي">
            <div className="ce-card-head">
              <h2>هيكل React التأسيسي — {activeNav?.label ?? state.activeScreen}</h2>
              <span className={`ce-tag ${metaQuery.isSuccess ? 'ok' : metaQuery.isError ? 'bad' : ''}`}>
                {metaQuery.isPending
                  ? 'جارٍ الاتصال بالمحرك'
                  : metaQuery.isError
                    ? 'تعذّر الاتصال'
                    : 'متصل بالمحرك'}
              </span>
            </div>

            <p className="explain">
              هذا الهيكل يثبت طبقة React وTypeScript وVite وTanStack Query وقناة الاتصال بمحرك Python.
              لم تُرحَّل الشاشات الخمس بعد، وتستمر واجهة العمل الحالية عبر <code>web/dist/index.html</code> دون تغيير.
            </p>

            {metaQuery.isError ? (
              <div className="notice warm" role="alert" style={{ marginTop: 12 }}>
                {getErrorMessage(metaQuery.error, 'فشل جلب بيانات meta من المحرك')}
              </div>
            ) : null}

            {metaQuery.isSuccess ? (
              <div className="matn-shell-grid">
                <div className="matn-shell-kv">
                  <div className="label">قناة النقل</div>
                  <div className="value">{api.adapter.transportKind()}</div>
                </div>
                <div className="matn-shell-kv">
                  <div className="label">إصدار عقد API</div>
                  <div className="value">{metaQuery.data.contract.api_version}</div>
                </div>
                <div className="matn-shell-kv">
                  <div className="label">عدد مراحل دورة الحياة</div>
                  <div className="value">{metaQuery.data.states.length}</div>
                </div>
                <div className="matn-shell-kv">
                  <div className="label">حالة الترخيص</div>
                  <div className="value">
                    {license?.enforcement_paused
                      ? 'مجمّد مؤقتًا (نسخة تجريبية)'
                      : license?.licensed
                        ? 'مفعّل'
                        : 'غير مفعّل'}
                  </div>
                </div>
              </div>
            ) : null}
          </section>
        ) : null}
      </main>
    </div>
  );
}
