import { useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Score, Spinner, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

export default function Career() {
  const [form, setForm] = useState({
    current_role: '', target_role: '', target_seniority: 'mid',
    target_industry: '', timeline_months: 6,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [evidence, setEvidence] = useState({});
  const roadmaps = useAsync(() => api.listRoadmaps(), []);

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createRoadmap({
        ...form,
        timeline_months: Number(form.timeline_months) || null,
      });
      roadmaps.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggle(roadmap, milestone) {
    setError(null);
    const completed = milestone.status === 'completed';
    try {
      await api.updateRoadmapMilestone(roadmap.id, milestone.id, {
        status: completed ? 'pending' : 'completed',
        evidence: evidence[milestone.id] || milestone.evidence || null,
      });
      roadmaps.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <PageHeader title="Career roadmaps" description="Turn your target role into milestones, projects and assessment checkpoints grounded in your evidence." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <Card className="mb-6">
        <h2 className="mb-3 text-lg font-semibold text-white">Create a roadmap</h2>
        <form className="grid gap-3 md:grid-cols-3" onSubmit={create}>
          <input className={inputClass} required placeholder="Current role" aria-label="Current role"
            value={form.current_role} onChange={(event) => setForm({ ...form, current_role: event.target.value })} />
          <input className={inputClass} required placeholder="Target role" aria-label="Target role"
            value={form.target_role} onChange={(event) => setForm({ ...form, target_role: event.target.value })} />
          <input className={inputClass} placeholder="Target industry" aria-label="Target industry"
            value={form.target_industry} onChange={(event) => setForm({ ...form, target_industry: event.target.value })} />
          <select className={inputClass} aria-label="Target seniority" value={form.target_seniority}
            onChange={(event) => setForm({ ...form, target_seniority: event.target.value })}>
            {['intern', 'junior', 'mid', 'senior', 'lead', 'management'].map((level) => <option key={level} value={level}>{level}</option>)}
          </select>
          <input className={inputClass} type="number" min="1" max="120" aria-label="Timeline in months"
            value={form.timeline_months} onChange={(event) => setForm({ ...form, timeline_months: event.target.value })} />
          <button className={buttonClass} type="submit" disabled={busy}>{busy ? 'Building…' : 'Generate roadmap'}</button>
        </form>
      </Card>

      {roadmaps.loading ? <Spinner /> : roadmaps.error ? <Notice>{roadmaps.error}</Notice> : roadmaps.data?.length ? (
        <div className="space-y-6">
          {roadmaps.data.map((roadmap) => {
            const completed = roadmap.milestones.filter((item) => item.status === 'completed').length;
            return (
              <Card key={roadmap.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-xl font-bold text-white">{roadmap.current_role} → {roadmap.target_role}</h2>
                    <p className="text-xs text-[#8f89ad]">{roadmap.target_seniority || 'role'} · {roadmap.timeline_months ? `${roadmap.timeline_months} months` : 'flexible timeline'} · {formatDate(roadmap.generated_at)}</p>
                  </div>
                  <span className="rounded-full bg-[#24244a] px-2.5 py-1 text-xs font-semibold uppercase text-[#c7c2e0]">{roadmap.status}</span>
                </div>
                {roadmap.summary && <p className="mt-3 max-w-3xl text-sm text-[#c7c2e0]">{roadmap.summary}</p>}
                <div className="mt-4 max-w-sm"><Score label={`${completed}/${roadmap.milestones.length} milestones completed`} value={roadmap.milestones.length ? Math.round(completed / roadmap.milestones.length * 100) : 0} /></div>

                <div className="mt-5 space-y-4">
                  {roadmap.milestones.map((milestone) => (
                    <div key={milestone.id} className={`rounded-xl border p-4 ${milestone.status === 'completed' ? 'border-emerald-800 bg-[#10261d]' : 'border-[#2a2a4a] bg-[#181832]'}`}>
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-white">{milestone.sequence}. {milestone.title}</p>
                          {milestone.description && <p className="mt-1 text-sm text-[#c7c2e0]">{milestone.description}</p>}
                        </div>
                        <button className={ghostButtonClass} onClick={() => toggle(roadmap, milestone)}>
                          {milestone.status === 'completed' ? 'Reopen' : 'Mark complete'}
                        </button>
                      </div>
                      <div className="mt-2 grid gap-2 md:grid-cols-2">
                        {milestone.skills?.length > 0 && <p className="text-xs text-[#9a96b5]"><span className="text-white">Skills:</span> {milestone.skills.join(', ')}</p>}
                        {milestone.projects?.length > 0 && <p className="text-xs text-[#9a96b5]"><span className="text-white">Projects:</span> {milestone.projects.join('; ')}</p>}
                        {milestone.interview_prep?.length > 0 && <p className="text-xs text-[#9a96b5]"><span className="text-white">Interview prep:</span> {milestone.interview_prep.join('; ')}</p>}
                        {milestone.assessment_checkpoint && Object.keys(milestone.assessment_checkpoint).length > 0 && (
                          <p className="text-xs text-indigo-200">Checkpoint: {JSON.stringify(milestone.assessment_checkpoint)}</p>
                        )}
                      </div>
                      {milestone.status !== 'completed' && (
                        <div className="mt-2 flex gap-2">
                          <input className={inputClass} placeholder="Evidence of completion (project, score…)"
                            value={evidence[milestone.id] || ''}
                            onChange={(event) => setEvidence({ ...evidence, [milestone.id]: event.target.value })} />
                        </div>
                      )}
                      {milestone.evidence && <p className="mt-2 text-xs text-emerald-300">Evidence: {milestone.evidence}</p>}
                    </div>
                  ))}
                </div>
              </Card>
            );
          })}
        </div>
      ) : <Empty>No roadmaps yet. Create one from your current role to a target role.</Empty>}
    </div>
  );
}