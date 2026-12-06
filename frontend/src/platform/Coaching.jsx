import { useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Score, Spinner, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

export default function Coaching() {
  const [form, setForm] = useState({ target_role: '', goals: '', interview_id: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const plans = useAsync(() => api.listCoachingPlans(), []);
  const progress = useAsync(() => api.getCoachingProgress(), []);

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const payload = { target_role: form.target_role || null, goals: form.goals || null };
      if (form.interview_id) payload.interview_id = Number(form.interview_id);
      await api.createCoachingPlan(payload);
      plans.reload();
      progress.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggle(plan, item) {
    setError(null);
    try {
      await api.updateCoachingItem(plan.id, item.id, item.status === 'completed' ? 'pending' : 'completed');
      plans.reload();
      progress.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  const summaries = progress.data?.plans || [];

  return (
    <div>
      <PageHeader title="AI career coach" description="Plans are grounded in your interview evidence. Suggestions are clearly separated from verified capabilities." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <Card className="mb-6">
        <h2 className="mb-3 text-lg font-semibold text-white">Generate a learning plan</h2>
        <form className="grid gap-3 md:grid-cols-[1fr_1fr_auto]" onSubmit={create}>
          <input className={inputClass} placeholder="Target role (optional)" value={form.target_role}
            onChange={(event) => setForm({ ...form, target_role: event.target.value })} />
          <input className={inputClass} placeholder="Your goals (optional)" value={form.goals}
            onChange={(event) => setForm({ ...form, goals: event.target.value })} />
          <button className={buttonClass} type="submit" disabled={busy}>{busy ? 'Building…' : 'Generate plan'}</button>
        </form>
        <p className="mt-2 text-xs text-[#7f7a9c]">A plan can take a few seconds while the model reviews your evidence.</p>
      </Card>

      {plans.loading ? <Spinner /> : plans.error ? <Notice>{plans.error}</Notice> : plans.data?.length ? (
        <div className="space-y-5">
          {plans.data.map((plan) => {
            const summary = summaries.find((item) => item.plan_id === plan.id);
            return (
              <Card key={plan.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold text-white">{plan.title}</h2>
                    <p className="text-xs text-[#8f89ad]">{formatDate(plan.created_at)} · {plan.target_role || 'general career growth'}</p>
                    {plan.summary && <p className="mt-2 max-w-3xl text-sm text-[#b9b4d0]">{plan.summary}</p>}
                  </div>
                  <span className="rounded-full bg-[#24244a] px-2.5 py-1 text-xs font-semibold uppercase text-[#c7c2e0]">{plan.status}</span>
                </div>
                {summary && (
                  <div className="mt-4 max-w-sm"><Score label={`${summary.items_completed}/${summary.items_total} items completed`} value={summary.completion_percent} /></div>
                )}
                <div className="mt-4 grid gap-3 lg:grid-cols-2">
                  {plan.items.map((item) => (
                    <div key={item.id} className={`rounded-lg border p-4 ${item.status === 'completed' ? 'border-emerald-800 bg-[#10261d]' : 'border-[#2a2a4a] bg-[#181832]'}`}>
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-semibold text-white">{item.competency}</p>
                        <button className={ghostButtonClass} onClick={() => toggle(plan, item)}>
                          {item.status === 'completed' ? 'Reopen' : 'Mark done'}
                        </button>
                      </div>
                      <p className="mt-1 text-sm text-[#c7c2e0]">{item.objective}</p>
                      <p className="mt-2 text-xs text-[#8f89ad]">
                        {item.current_level || 'current'} → {item.target_level || 'target'}
                        {item.estimated_effort ? ` · ${item.estimated_effort}` : ''}
                      </p>
                      {item.activities?.length > 0 && (
                        <p className="mt-2 text-xs text-[#9a96b5]"><span className="text-white">Activities:</span> {item.activities.join('; ')}</p>
                      )}
                      {item.exercises?.length > 0 && (
                        <p className="mt-1 text-xs text-[#9a96b5]"><span className="text-white">Practice:</span> {item.exercises.join('; ')}</p>
                      )}
                      {item.completion_criteria && (
                        <p className="mt-2 text-xs text-indigo-200">Done when: {item.completion_criteria}</p>
                      )}
                    </div>
                  ))}
                </div>
                {plan.verified_capabilities?.length > 0 && (
                  <div className="mt-4 rounded-lg bg-[#141c35] p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-indigo-200">Verified by evidence</p>
                    <p className="mt-1 text-xs text-[#b9b4d0]">
                      {plan.verified_capabilities.map((item) => `${item.competency} (${item.average_score}/5)`).join(' · ')}
                    </p>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      ) : <Empty>No coaching plans yet. Generate one after an interview to target your weakest competencies.</Empty>}
    </div>
  );
}