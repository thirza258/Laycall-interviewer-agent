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
            {user && !user.email_verified && (
              <button type="button" className={ghostButtonClass} onClick={async () => {
                setError(null);
                try {
                  await api.resendVerification();
                  setMessage('A new verification link has been sent to your inbox.');
                } catch (err) {
                  setError(err.message);
                }
              }}>
                Resend verification email
              </button>
            )}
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
          <p className="mt-2 text-xs text-[#7f7a9c]">Administrators can disable models. Your preference never overrides an unavailable provider.</p>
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
                <li key={session.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#181832] p-3 text-sm">
                  <div>
                    <p className="text-white">{session.user_agent || 'Unknown device'}</p>
                    <p className="text-xs text-[#7f7a9c]">{session.ip_address || 'IP unavailable'} · expires {formatDate(session.expires_at)}</p>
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
          <p className="mt-3 text-xs text-[#8f89ad]">Exports include profile, interview summaries and resume metadata. Resume files must be downloaded separately.</p>
        </Card>

        <Card className="border-red-900/60">
          <h2 className="mb-3 text-lg font-semibold text-red-300">Delete account</h2>
          <p className="text-xs text-[#9a96b5]">This permanently removes your account, interviews, reports, coaching plans and stored resumes.</p>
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