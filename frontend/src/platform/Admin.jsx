import { useState } from 'react';
import * as api from '../api';
import { useAuth } from '../auth/AuthContext';
import { Card, Empty, Notice, PageHeader, Spinner, buttonClass, inputClass, useAsync } from './ui';

export default function Admin() {
  const { user } = useAuth();
  const [form, setForm] = useState({ promptId: 'answer_evaluation', system: '', activate: true });
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const operations = useAsync(() => api.getAdminAiOperations(7), []);
  const prompts = useAsync(() => api.listPrompts(), []);
  const aiSettings = useAsync(() => api.getAiSettings(), []);

  if (!user?.is_admin) return <Notice>Administrator access required.</Notice>;

  async function createVersion(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await api.createPromptVersion(form.promptId, {
        task_type: form.promptId,
        system_instructions: form.system,
        template: '',
        activate: form.activate,
      });
      setMessage(`Created version ${result.version}${result.is_active ? ' and activated it' : ''}.`);
      prompts.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="Administration" description="Prompt versions, model routing and AI operations. Sensitive prompt content is not logged." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}
      {message && <div className="mb-4"><Notice kind="success">{message}</Notice></div>}

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">Prompt registry</h2>
          {prompts.loading ? <Spinner /> : prompts.error ? <Notice>{prompts.error}</Notice> : (
            <div className="max-h-72 space-y-1 overflow-y-auto">
              {prompts.data.prompts.map((prompt) => (
                <div key={`${prompt.prompt_id}-${prompt.version}`} className="flex items-center justify-between rounded-lg bg-[#181832] px-3 py-2 text-xs">
                  <span className="text-white">{prompt.prompt_id} v{prompt.version}</span>
                  <span className={prompt.is_active ? 'text-emerald-300' : 'text-[#7f7a9c]'}>{prompt.is_active ? 'active' : prompt.status}</span>
                </div>
              ))}
              {prompts.data.builtin_only.map((prompt) => (
                <div key={`builtin-${prompt.prompt_id}`} className="flex items-center justify-between rounded-lg bg-[#141c35] px-3 py-2 text-xs">
                  <span className="text-indigo-200">{prompt.prompt_id} (built-in)</span>
                  <span className="text-[#7f7a9c]">v{prompt.version}</span>
                </div>
              ))}
            </div>
          )}
          <form className="mt-4 space-y-2" onSubmit={createVersion}>
            <input className={inputClass} value={form.promptId} aria-label="Prompt ID"
              onChange={(event) => setForm({ ...form, promptId: event.target.value })} />
            <textarea className={inputClass} rows={4} required minLength={10} placeholder="New system instructions"
              value={form.system} onChange={(event) => setForm({ ...form, system: event.target.value })} />
            <label className="flex items-center gap-2 text-xs text-[#c7c2e0]">
              <input type="checkbox" checked={form.activate} onChange={(event) => setForm({ ...form, activate: event.target.checked })} />
              Activate immediately
            </label>
            <button className={buttonClass} type="submit" disabled={busy}>Create version</button>
          </form>
        </Card>

        <Card>
          <h2 className="mb-3 text-lg font-semibold text-white">AI operations (7 days)</h2>
          {operations.loading ? <Spinner /> : operations.error ? <Notice>{operations.error}</Notice> : operations.data.requests === 0 ? <Empty>No traces in this window.</Empty> : (
            <div className="grid gap-3 sm:grid-cols-2">
              {[
                ['Requests', operations.data.requests],
                ['Failure rate', `${Math.round(operations.data.failure_rate * 100)}%`],
                ['Retry rate', `${Math.round(operations.data.retry_rate * 100)}%`],
                ['Avg latency', `${operations.data.latency_avg_ms} ms`],
                ['P95 latency', `${operations.data.latency_p95_ms} ms`],
                ['Tokens', operations.data.tokens],
                ['Estimated cost', `$${operations.data.estimated_cost_usd}`],
                ['Cost / report', operations.data.cost_per_completed_interview_usd != null ? `$${operations.data.cost_per_completed_interview_usd}` : '—'],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-[#181832] p-3">
                  <p className="text-[11px] uppercase text-[#8f89ad]">{label}</p>
                  <p className="text-lg font-bold text-white">{value}</p>
                </div>
              ))}
            </div>
          )}
          <h3 className="mt-4 text-sm font-semibold text-white">Routing</h3>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-[#0e0e1f] p-3 text-xs text-[#b9b4d0]">
            {JSON.stringify(aiSettings.data?.routing || {}, null, 2)}
          </pre>
        </Card>
      </div>
    </div>
  );
}