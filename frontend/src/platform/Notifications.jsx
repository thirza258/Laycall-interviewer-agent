import { useState } from 'react';
import * as api from '../api';
import { useAuth } from '../auth/AuthContext';
import { Card, Empty, Notice, PageHeader, Spinner, formatDate, ghostButtonClass, useAsync } from './ui';

export default function Notifications() {
  const { user, setUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const list = useAsync(() => api.listNotifications({ page_size: 50 }), []);
  const preferences = user?.profile?.notification_preferences || {};

  async function markAll() {
    setBusy(true);
    try {
      await api.markAllNotificationsRead();
      list.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggle(key) {
    const next = { ...preferences, [key]: !preferences[key] };
    setUser({ ...user, profile: { ...user.profile, notification_preferences: next } });
    try {
      await api.updateNotificationPreferences({ [key]: next[key] });
    } catch (err) {
      setError(err.message);
    }
  }

  if (list.loading) return <Spinner />;
  if (list.error) return <Notice>{list.error}</Notice>;

  return (
    <div>
      <PageHeader title="Notifications" description="In-app notices for reports, learning plans, milestones and account security."
        actions={<button className={ghostButtonClass} onClick={markAll} disabled={busy}>Mark all read</button>} />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Inbox</h2>
          {list.data.items.length === 0 ? <Empty>No notifications yet.</Empty> : (
            <ul className="divide-y divide-[#24244a]">
              {list.data.items.map((item) => (
                <li key={item.id} className={`py-3 ${item.read ? 'opacity-70' : ''}`}>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="text-sm font-semibold text-white">{item.title}</p>
                    <span className="text-[11px] text-[#7f7a9c]">{formatDate(item.created_at, true)}</span>
                  </div>
                  <p className="mt-1 text-sm text-[#9a96b5]">{item.body}</p>
                  {!item.read && (
                    <button className="mt-1 text-[11px] text-indigo-300" onClick={async () => { await api.markNotificationRead(item.id); list.reload(); }}>Mark read</button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Preferences</h2>
          <p className="mb-3 text-xs text-[#8f89ad]">Security alerts cannot be disabled. Sensitive details are never shown on the lock screen.</p>
          <div className="space-y-2">
            {[
              ['interview_reminders', 'Interview reminders'],
              ['learning_reminders', 'Learning plan reminders'],
              ['evaluation_complete', 'Evaluation and report completion'],
              ['milestones', 'Skill development milestones'],
            ].map(([key, label]) => (
              <label key={key} className="flex items-center justify-between rounded-lg bg-[#181832] px-3 py-2 text-sm text-[#c7c2e0]">
                {label}
                <input type="checkbox" checked={preferences[key] !== false} onChange={() => toggle(key)} />
              </label>
            ))}
            <label className="flex items-center justify-between rounded-lg bg-[#181832] px-3 py-2 text-sm text-[#c7c2e0]">
              Show sensitive detail on lock screen
              <input type="checkbox" checked={Boolean(preferences.lock_screen_detail)} onChange={() => toggle('lock_screen_detail')} />
            </label>
          </div>
        </Card>
      </div>
    </div>
  );
}