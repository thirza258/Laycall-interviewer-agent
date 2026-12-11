import { useState } from 'react';
import * as api from '../api';
import { useAuth } from '../auth/AuthContext';
import { Card, Empty, Notice, PageHeader, Radar, Score, Spinner, Status, formatDate, useAsync } from './ui';

export default function Dashboard() {
  const { user } = useAuth();
  const [refreshKey, setRefreshKey] = useState(0);
  const state = useAsync(async () => {
    const [dashboard, performance, notifications] = await Promise.all([
      api.getDashboard(),
      api.getPerformance(),
      api.listNotifications({ page_size: 5 }),
    ]);
    return { dashboard, performance, notifications };
  }, [refreshKey]);

  async function markRead(id) {
    await api.markNotificationRead(id);
    setRefreshKey((key) => key + 1);
  }

  if (state.loading) return <Spinner label="Loading your dashboard…" />;
  if (state.error) return <Notice>{state.error}</Notice>;
  const { dashboard, performance, notifications } = state.data;

  return (
    <div>
      <PageHeader
        title={`Welcome back, ${user?.display_name?.split(' ')[0] || 'there'}`}
        description="Your interview activity, evidence-based progress and next actions."
        actions={<a className="rounded-lg bg-violet-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-violet-500" href="#/interviews">Start an interview</a>}
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ['Interviews', dashboard.total_interviews, 'All sessions'],
          ['Completed', dashboard.completed_interviews, 'Reports available'],
          ['In progress', dashboard.in_progress_interviews, 'Ready to continue'],
          ['Average score', dashboard.average_score != null ? `${dashboard.average_score}%` : '—', 'Across reports'],
        ].map(([label, value, hint]) => (
          <Card key={label}>
            <p className="text-xs uppercase tracking-wider text-[#8f8f8f]">{label}</p>
            <p className="mt-2 text-3xl font-bold text-white">{value}</p>
            <p className="mt-1 text-xs text-[#707070]">{hint}</p>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.35fr_1fr]">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white">Recent interviews</h2>
            <a className="text-xs text-violet-300 hover:text-violet-200" href="#/history">View history</a>
          </div>
          {dashboard.recent.length === 0 ? <Empty>No interviews yet. Start with a role and a resume.</Empty> : (
            <ul className="divide-y divide-[#303030]">
              {dashboard.recent.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <div>
                    <p className="text-sm font-medium text-white">{item.title || item.role || `Interview #${item.id}`}</p>
                    <p className="text-xs text-[#8f8f8f]">{formatDate(item.created_at)} · {item.interview_type}</p>
                  </div>
                  <Status status={item.status} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Competency profile</h2>
          {performance.competencies.length >= 3 ? (
            <Radar items={performance.competencies.map((item) => ({ ...item, average_score: item.average_score }))} />
          ) : (
            <div className="space-y-3">
              {performance.competencies.length === 0
                ? <Empty>Complete an interview and evaluate answers to build your competency profile.</Empty>
                : performance.competencies.slice(0, 5).map((item) => <Score key={item.competency} label={item.competency} value={item.average_score} max={5} />)}
            </div>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Notifications</h2>
          {notifications.items.length === 0 ? <Empty>Nothing new.</Empty> : (
            <ul className="space-y-2">
              {notifications.items.map((item) => (
                <li key={item.id} className="rounded-lg bg-[#242424] p-3">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-white">{item.title}</p>
                    {!item.read && <button className="text-[11px] text-violet-300" onClick={() => markRead(item.id)}>Mark read</button>}
                  </div>
                  <p className="mt-1 text-xs text-[#a3a3a3]">{item.body}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Free for everyone</h2>
          <p className="text-sm text-[#a3a3a3]">Every practice mode, report, coaching tool and workspace feature is available without a plan or usage limit.</p>
          <p className="mt-3 text-xs text-[#7a7a7a]">You can connect your own OpenRouter API key in Settings. It is used only for your account&apos;s AI requests.</p>
          <a href="#/settings" className="mt-4 inline-block text-xs text-violet-300">Manage AI settings</a>
        </Card>
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Milestones</h2>
          {performance.milestones.length === 0 ? <Empty>Your first completed interview unlocks milestones.</Empty> : (
            <ul className="space-y-2">
              {performance.milestones.slice(0, 4).map((item) => (
                <li key={item.key} className="rounded-lg bg-[#242424] p-3">
                  <p className="text-sm font-medium text-white">{item.title}</p>
                  <p className="mt-0.5 text-xs text-[#a3a3a3]">{item.description}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}