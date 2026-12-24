import { useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { ceQueryKeys } from '../api/ceApi';
import { getErrorMessage } from '../api/errors';
import { Dashboard } from '../features/dashboard/Dashboard';
import { Models } from '../features/models/Models';
import { Reception } from '../features/reception/Reception';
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
 * Gradual React migration shell (react-shell.html).
 * Phase 2.3 has Dashboard, Reception, and Models migrated; Editor and Settings remain
 * honest temporary placeholders while web/dist/index.html stays on Vanilla JS.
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
  const isDashboard = state.activeScreen === 'dashboard';
  const isReception = state.activeScreen === 'reception';
  const isModels = state.activeScreen === 'models';
  const isMigratedScreen = isDashboard || isReception || isModels;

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
        <nav className="ce-nav matn-react-nav" aria-label="الشاشات الرئيسية">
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

      <main className={session.phase === 'ready' && isMigratedScreen && metaQuery.isSuccess ? 'matn-shell-main-flush' : 'matn-shell-main'}>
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

        {session.phase === 'ready' && metaQuery.isPending ? (
          <section className="ce-card matn-shell-card" aria-busy="true">
            <p className="muted">جارٍ الاتصال بالمحرك...</p>
          </section>
        ) : null}

        {session.phase === 'ready' && metaQuery.isError ? (
          <section className="ce-card matn-shell-card" role="alert">
            <div className="ce-card-head">
              <h2>تعذّر الاتصال</h2>
              <span className="ce-tag bad">خطأ</span>
            </div>
            <div className="notice warm">
              {getErrorMessage(metaQuery.error, 'فشل جلب بيانات meta من المحرك')}
            </div>
          </section>
        ) : null}

        {session.phase === 'ready' && metaQuery.isSuccess && isDashboard ? (
          <Dashboard meta={metaQuery.data} />
        ) : null}

        {session.phase === 'ready' && metaQuery.isSuccess && isReception ? (
          <Reception meta={metaQuery.data} />
        ) : null}

        {session.phase === 'ready' && metaQuery.isSuccess && isModels ? (
          <Models meta={metaQuery.data} />
        ) : null}

        {session.phase === 'ready' && metaQuery.isSuccess && !isMigratedScreen ? (
          <section className="ce-card matn-shell-card" aria-label="شاشة قيد الترحيل">
            <div className="ce-card-head">
              <h2>{activeNav?.label ?? state.activeScreen} — لم تُرحّل بعد</h2>
              <span className="ce-tag warn">مؤقت</span>
            </div>
            <p className="explain">
              هذه الشاشة لا تزال تعمل عبر واجهة Vanilla JS الحالية في <code>web/dist/index.html</code> ولم يبدأ ترحيلها إلى React في هذه المرحلة (المرحلة 2.3 تخص لوحة القيادة والاستقبال ونماذج العقود فقط، مع إبقاء المحرر والإعدادات دون ترحيل).
            </p>
            {state.activeScreen === 'editor' && state.selectedDepotId != null ? (
              <div className="notice matn-dash-notice" style={{ marginTop: 12 }}>
                تم استلام طلب فتح الملف رقم <strong className="mono">#{state.selectedDepotId}</strong>.
              </div>
            ) : null}
            {state.activeScreen === 'settings' && state.settingsAnchor === 'library' ? (
              <div className="notice matn-dash-notice" style={{ marginTop: 12 }}>
                تم استلام طلب الانتقال إلى قسم <strong>القوالب المرجعية في الإعدادات</strong>.
              </div>
            ) : null}
            {state.notice ? (
              <div className="notice matn-dash-notice" style={{ marginTop: 12 }}>
                {state.notice}
              </div>
            ) : null}
            <div style={{ marginTop: 14 }}>
              <button
                className="btn outline small"
                type="button"
                onClick={() => dispatch({ type: 'navigate', screen: 'dashboard' })}
              >
                العودة إلى لوحة القيادة
              </button>
            </div>
          </section>
        ) : null}
      </main>

      {session.phase === 'ready' && metaQuery.isSuccess ? (
        <footer className="matn-shell-foot" aria-label="حالة الاتصال بالمحرك">
          <span>متصل بالمحرك</span>
          <span>·</span>
          <span>{api.adapter.transportKind()}</span>
          <span>·</span>
          <span>عقد API {metaQuery.data.contract.api_version}</span>
          <span>·</span>
          <span>
            {license?.enforcement_paused
              ? 'مجمّد مؤقتًا (نسخة تجريبية)'
              : license?.licensed
                ? 'ترخيص مفعّل'
                : 'غير مفعّل'}
          </span>
        </footer>
      ) : null}
    </div>
  );
}
