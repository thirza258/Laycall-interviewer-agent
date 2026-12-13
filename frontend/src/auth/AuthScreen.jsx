import { useEffect, useState } from 'react';
import * as api from '../api';
import { useAuth } from './AuthContext';
import useAppRoute from '../hooks/useAppRoute';

const inputClass = 'w-full rounded-lg border border-[#3a3a3a] bg-[#202020] px-3.5 py-2.5 text-sm text-white placeholder:text-[#666] focus:border-violet-500 focus:outline-none';
const buttonClass = 'w-full rounded-lg bg-violet-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-violet-500 disabled:cursor-not-allowed disabled:bg-[#333] disabled:text-[#777]';

export default function AuthScreen() {
  const route = useAppRoute();
  const { login, register, error, setError } = useAuth();
  const [mode, setMode] = useState('login');
  const [form, setForm] = useState({ email: '', password: '', displayName: '' });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);
  const [oauth, setOauth] = useState({ enabled: false });

  const isReset = route.section === 'reset-password';
  const token = route.params.token;

  useEffect(() => {
    api.getAuthConfig().then(setOauth).catch(() => {});
  }, []);

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      if (isReset) {
        await api.confirmPasswordReset(token, form.password);
        setMessage('Password changed. Sign in with your new password.');
        setMode('login');
      } else if (mode === 'forgot') {
        await api.requestPasswordReset(form.email);
        setMessage('If an account exists for that email, a reset link has been sent.');
      } else if (mode === 'register') {
        await register(form.email, form.password, form.displayName);
        window.location.hash = route.section === 'organizations' && route.parts?.[1] === 'join'
          ? window.location.hash
          : '#/dashboard';
      } else {
        await login(form.email, form.password);
        window.location.hash = route.section === 'organizations' && route.parts?.[1] === 'join'
          ? window.location.hash
          : '#/dashboard';
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function startGoogle() {
    setError(null);
    try {
      const data = await api.getGoogleAuthUrl();
      window.location.href = data.authorization_url;
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-[#111111] px-4 py-10 text-white">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <a href="/" className="inline-flex items-center gap-3 no-underline">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-xl font-black text-neutral-900">L</span>
            <span className="text-left">
              <span className="block text-xl font-bold">Laycall</span>
              <span className="block text-xs text-violet-300">Interview & career platform</span>
            </span>
          </a>
        </div>

        <div className="rounded-2xl border border-[#303030] bg-[#191919] p-6 shadow-2xl shadow-black/30">
          <h1 className="text-xl font-semibold">
            {isReset ? 'Choose a new password'
              : mode === 'register' ? 'Create your account' : mode === 'forgot' ? 'Reset your password' : 'Welcome back'}
          </h1>
          <p className="mt-1 mb-5 text-sm text-[#a3a3a3]">
            {isReset ? 'Enter a strong new password. All other sessions will be signed out.'
              : mode === 'register' ? 'Practice interviews, track progress and build your career plan.'
                : mode === 'forgot' ? 'We will email a single-use reset link if the account exists.'
                  : 'Sign in to continue where you left off.'}
          </p>

          <form className="flex flex-col gap-3.5" onSubmit={submit}>
            {!isReset && mode !== 'forgot' && (
              <label className="flex flex-col gap-1.5 text-sm text-[#d4d4d4]">
                Email
                <input className={inputClass} type="email" autoComplete="email" required
                  value={form.email} onChange={(event) => update('email', event.target.value)} />
              </label>
            )}
            {mode === 'register' && (
              <label className="flex flex-col gap-1.5 text-sm text-[#d4d4d4]">
                Display name
                <input className={inputClass} type="text" required minLength={2} maxLength={80}
                  value={form.displayName} onChange={(event) => update('displayName', event.target.value)} />
              </label>
            )}
            {(mode === 'forgot') && (
              <label className="flex flex-col gap-1.5 text-sm text-[#d4d4d4]">
                Email
                <input className={inputClass} type="email" autoComplete="email" required
                  value={form.email} onChange={(event) => update('email', event.target.value)} />
              </label>
            )}
            {(isReset || mode !== 'forgot') && (
              <label className="flex flex-col gap-1.5 text-sm text-[#d4d4d4]">
                {isReset ? 'New password' : 'Password'}
                <input className={inputClass} type="password"
                  autoComplete={mode === 'register' || isReset ? 'new-password' : 'current-password'}
                  required minLength={isReset || mode === 'register' ? 10 : 1}
                  value={form.password} onChange={(event) => update('password', event.target.value)} />
                {(isReset || mode === 'register') && (
                  <span className="text-[11px] text-[#7a7a7a]">
                    At least 10 characters, combining two of: lowercase, uppercase, digits, symbols.
                  </span>
                )}
              </label>
            )}
            <button className={buttonClass} type="submit" disabled={busy}>
              {busy ? 'Working…' : isReset ? 'Set new password'
                : mode === 'register' ? 'Create account' : mode === 'forgot' ? 'Send reset link' : 'Sign in'}
            </button>
          </form>

          {oauth.google_oauth_enabled && !isReset && (
            <>
              <div className="my-4 flex items-center gap-3 text-[11px] uppercase tracking-widest text-[#707070]">
                <span className="h-px flex-1 bg-[#333333]" /> or <span className="h-px flex-1 bg-[#333333]" />
              </div>
              <button type="button" onClick={startGoogle}
                className="w-full rounded-lg border border-[#404040] bg-[#242424] px-4 py-2.5 text-sm font-medium text-white hover:bg-[#2f2f2f]">
                Continue with Google
              </button>
            </>
          )}

          {error && <p role="alert" className="mt-4 rounded-lg bg-[#2d1111] px-3 py-2 text-sm text-red-300">{error}</p>}
          {message && <p role="status" className="mt-4 rounded-lg bg-[#10261d] px-3 py-2 text-sm text-emerald-300">{message}</p>}

          <div className="mt-5 flex flex-wrap justify-between gap-2 text-xs text-[#8f8f8f]">
            {!isReset && mode === 'login' && (
              <>
                <button type="button" className="hover:text-white" onClick={() => setMode('forgot')}>Forgot password?</button>
                <button type="button" className="hover:text-white" onClick={() => setMode('register')}>Create an account</button>
              </>
            )}
            {(isReset || mode !== 'login') && (
              <button type="button" className="hover:text-white" onClick={() => setMode('login')}>Back to sign in</button>
            )}
          </div>
        </div>

        <p className="mt-6 text-center text-[11px] leading-relaxed text-[#707070]">
          By continuing you agree to the{' '}
          <a className="text-violet-300 hover:text-violet-200" href="#/terms">terms</a> and{' '}
          <a className="text-violet-300 hover:text-violet-200" href="#/privacy">privacy policy</a>.
          Your resume and interview data are private to your account.
        </p>
      </div>
    </div>
  );
}