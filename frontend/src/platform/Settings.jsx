import { useState } from 'react';
import * as api from '../api';
import { useAuth } from '../auth/AuthContext';
import { Card, Notice, PageHeader, Spinner, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

export default function Settings() {
  const { user, setUser, logout } = useAuth();
  const [profile, setProfile] = useState({
    display_name: user?.display_name || '',
    headline: user?.profile?.headline || '',
    location: user?.profile?.location || '',
    target_role: user?.profile?.target_role || '',
    current_role: user?.profile?.current_role || '',
    seniority: user?.profile?.seniority || '',
    career_goals: user?.profile?.career_goals || '',
  });
  const [ai, setAi] = useState(user?.profile?.ai_preferences || { mode: 'balanced', default_model: '', preferred_provider: '' });
  const [passwords, setPasswords] = useState({ current: '', next: '' });
  const [deletePassword, setDeletePassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const sessions = useAsync(() => api.listSessions(), []);
  const models = useAsync(() => api.getAiModels(), []);
  const openRouterKey = useAsync(() => api.getOpenRouterKey(), []);
  const [keyInput, setKeyInput] = useState('');
  const [keyBusy, setKeyBusy] = useState(false);

  async function saveProfile(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateProfile(profile);
      setUser(updated);
      setMessage('Profile saved.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveAi(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.updateAiPreferences({
        mode: ai.mode,
        default_model: ai.default_model || null,
        preferred_provider: ai.preferred_provider || null,
      });
      setMessage('AI preferences saved.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveOpenRouterKey(event) {
    event.preventDefault();
    if (!keyInput.trim()) return;
    setKeyBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.saveOpenRouterKey(keyInput.trim());
      setKeyInput('');
      await Promise.all([openRouterKey.reload(), models.reload()]);
      setMessage('OpenRouter key saved. It will be used for your AI requests.');
    } catch (err) {
      setError(err.message);
    } finally {
      setKeyBusy(false);
    }
  }

  async function removeOpenRouterKey() {
    setKeyBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.deleteOpenRouterKey();
      await Promise.all([openRouterKey.reload(), models.reload()]);
      setMessage('OpenRouter key removed. Your account will use the shared provider when available.');
    } catch (err) {
      setError(err.message);
    } finally {
      setKeyBusy(false);
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await api.changePassword(passwords.current, passwords.next);
      setPasswords({ current: '', next: '' });
      setMessage('Password changed. Other sessions were signed out.');
      sessions.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id) {
    try {
      await api.revokeSession(id);
      sessions.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  async function exportData() {
    try {
      const data = await api.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'laycall-export.json';
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeAccount() {
    if (!window.confirm('Permanently delete your account, interviews, reports and stored resumes?')) return;
    try {
      await api.deleteAccount(deletePassword);
      await logout();
    } catch (err) {
      setError(err.message);
    }
  }

  const availableModels = (models.data?.models || []).filter((model) => model.available);

  return (
    <div>
      <PageHeader title="Settings" description="Profile, security, AI preferences and data controls." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}
      {message && <div className="mb-4"><Notice kind="success">{message}</Notice></div>}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Professional profile</h2>
          <form className="space-y-3" onSubmit={saveProfile}>
            <input className={inputClass} aria-label="Display name" value={profile.display_name} required minLength={2}
              onChange={(event) => setProfile({ ...profile, display_name: event.target.value })} placeholder="Display name" />
            <input className={inputClass} value={profile.headline} placeholder="Headline"
              onChange={(event) => setProfile({ ...profile, headline: event.target.value })} />
            <input className={inputClass} value={profile.location} placeholder="Location"
              onChange={(event) => setProfile({ ...profile, location: event.target.value })} />
            <div className="grid gap-3 sm:grid-cols-2">
              <input className={inputClass} value={profile.current_role} placeholder="Current role"
                onChange={(event) => setProfile({ ...profile, current_role: event.target.value })} />
              <input className={inputClass} value={profile.target_role} placeholder="Target role"
                onChange={(event) => setProfile({ ...profile, target_role: event.target.value })} />
            </div>
            <input className={inputClass} value={profile.seniority} placeholder="Seniority"
              onChange={(event) => setProfile({ ...profile, seniority: event.target.value })} />
            <textarea className={inputClass} rows={3} value={profile.career_goals} placeholder="Career goals"
              onChange={(event) => setProfile({ ...profile, career_goals: event.target.value })} />
            <button className={buttonClass} type="submit" disabled={busy}>Save profile</button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">AI preferences</h2>
          <form className="space-y-3" onSubmit={saveAi}>
            <select className={inputClass} aria-label="AI mode" value={ai.mode || 'balanced'}
              onChange={(event) => setAi({ ...ai, mode: event.target.value })}>
              <option value="balanced">Balanced</option>
              <option value="cost">Cost conscious</option>
              <option value="quality">Quality focused</option>
              <option value="latency">Latency focused</option>
            </select>
            <select className={inputClass} aria-label="Default model" value={ai.default_model || ''}
              onChange={(event) => setAi({ ...ai, default_model: event.target.value })}>
              <option value="">Automatic routing</option>
              {availableModels.map((model) => <option key={model.model} value={model.model}>{model.display_name}</option>)}
            </select>
            <select className={inputClass} aria-label="Preferred provider" value={ai.preferred_provider || ''}
              onChange={(event) => setAi({ ...ai, preferred_provider: event.target.value })}>
              <option value="">Automatic provider</option>
              {[...new Set(availableModels.map((model) => model.provider))].map((provider) => (
                <option key={provider} value={provider}>{provider}</option>
              ))}
            </select>
            <button className={buttonClass} type="submit" disabled={busy}>Save AI preferences</button>
          </form>
          <p className="mt-2 text-xs text-[#7a7a7a]">Administrators can disable models. Your preference never overrides an unavailable provider.</p>
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">OpenRouter API key</h2>
          <p className="text-xs text-[#a3a3a3]">
            Optional. Use your own OpenRouter account for AI requests. The key is encrypted at rest,
            never returned by the API, and used only for your account.
          </p>
          {openRouterKey.loading ? <Spinner /> : openRouterKey.error ? <div className="mt-3"><Notice>{openRouterKey.error}</Notice></div> : (
            <div className="mt-3 rounded-lg border border-[#2f2f2f] bg-[#1f1f1f] p-3 text-sm">
              {openRouterKey.data?.configured ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-white">Personal key active</p>
                    <p className="mt-0.5 font-mono text-xs text-[#a3a3a3]">{openRouterKey.data.masked_key}</p>
                  </div>
                  <button type="button" className={ghostButtonClass} disabled={keyBusy} onClick={removeOpenRouterKey}>
                    Remove key
                  </button>
                </div>
              ) : (
                <p className="text-[#b8b8b8]">
                  No personal key yet. {openRouterKey.data?.server_fallback_available
                    ? 'The shared free OpenRouter configuration will be used when available.'
                    : 'Add a key to enable AI features.'}
                </p>
              )}
            </div>
          )}
          <form className="mt-3 flex flex-col gap-2 sm:flex-row" onSubmit={saveOpenRouterKey}>
            <input
              className={inputClass}
              type="password"
              autoComplete="off"
              spellCheck={false}
              minLength={16}
              maxLength={520}
              value={keyInput}
              onChange={(event) => setKeyInput(event.target.value)}
              aria-label="OpenRouter API key"
              placeholder="sk-or-v1-…"
            />
            <button className={buttonClass} type="submit" disabled={keyBusy || !keyInput.trim()}>
              {keyBusy ? 'Saving…' : 'Save key'}
            </button>
          </form>
          <p className="mt-2 text-xs text-[#7a7a7a]">
            Create or manage keys at{' '}
            <a className="text-violet-300 hover:text-violet-200" href="https://openrouter.ai/keys" target="_blank" rel="noreferrer">
              openrouter.ai/keys
            </a>. Every Laycall feature is free; your provider account&apos;s own limits apply.
          </p>
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Password</h2>
          <form className="space-y-3" onSubmit={changePassword}>
            <input className={inputClass} type="password" autoComplete="current-password" required placeholder="Current password"
              value={passwords.current} onChange={(event) => setPasswords({ ...passwords, current: event.target.value })} />
            <input className={inputClass} type="password" autoComplete="new-password" required minLength={10} placeholder="New password"
              value={passwords.next} onChange={(event) => setPasswords({ ...passwords, next: event.target.value })} />
            <button className={buttonClass} type="submit" disabled={busy}>Change password</button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Active sessions</h2>
          {sessions.loading ? <Spinner /> : sessions.error ? <Notice>{sessions.error}</Notice> : (
            <ul className="space-y-2">
              {sessions.data.map((session) => (
                <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#242424] p-3 text-sm">
                  <div>
                    <p className="text-white">{session.user_agent || 'Unknown device'}</p>
                    <p className="text-xs text-[#7a7a7a]">{session.ip_address || 'IP unavailable'} · expires {formatDate(session.expires_at)}</p>
                  </div>
                  <button className={ghostButtonClass} onClick={() => revoke(session.id)}>Revoke</button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Your data</h2>
          <button className={ghostButtonClass} onClick={exportData}>Download my data (JSON)</button>
          <p className="mt-3 text-xs text-[#8f8f8f]">Exports include profile, interview summaries and resume metadata. Resume files must be downloaded separately.</p>
        </Card>

        <Card className="border-red-900/60">
          <h2 className="mb-3 text-lg font-semibold text-red-300">Delete account</h2>
          <p className="text-xs text-[#a3a3a3]">This permanently removes your account, interviews, reports, coaching plans and stored resumes.</p>
          <input className={`${inputClass} mt-3`} type="password" placeholder="Confirm password (if you have one)"
            value={deletePassword} onChange={(event) => setDeletePassword(event.target.value)} />
          <button className="mt-3 rounded-lg bg-red-700 px-3.5 py-2 text-sm font-semibold text-white hover:bg-red-600" onClick={removeAccount}>
            Delete my account
          </button>
        </Card>
      </div>
    </div>
  );
}