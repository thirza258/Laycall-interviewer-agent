import { useState } from 'react';
import Editor, { loader } from '@monaco-editor/react';
import * as monaco from 'monaco-editor';
import editorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';
import 'monaco-editor/min/vs/editor/editor.main.css';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Spinner, Status, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

self.MonacoEnvironment = { getWorker: () => new editorWorker() };
loader.config({ monaco });

const LANGUAGES = [
  ['python', 'Python'], ['javascript', 'JavaScript'], ['typescript', 'TypeScript'],
  ['java', 'Java'], ['cpp', 'C++'], ['go', 'Go'],
];
const MONACO_LANGUAGE = { python: 'python', javascript: 'javascript', typescript: 'typescript', java: 'java', cpp: 'cpp', go: 'go' };

function TestResults({ result }) {
  if (!result) return null;
  return (
    <div className="mt-4 space-y-2">
      {result.results?.map((test, index) => (
        <div key={index} className={`rounded-lg p-3 text-xs ${test.passed ? 'bg-[#10261d]' : 'bg-[#2d1111]'}`}>
          <div className="flex justify-between gap-2">
            <span className="font-semibold text-white">{test.name}</span>
            <span className={test.passed ? 'text-emerald-300' : 'text-red-300'}>{test.passed ? 'Passed' : 'Failed'}</span>
          </div>
          {test.error && <pre className="mt-1 overflow-x-auto whitespace-pre-wrap text-red-200">{test.error}</pre>}
          {!test.passed && test.expected_output != null && (
            <div className="mt-1 grid gap-1 text-[#c7c2e0]">
              <span>Expected: <code>{test.expected_output || '(empty)'}</code></span>
              <span>Actual: <code>{test.actual_output || '(empty)'}</code></span>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export default function CodingLab() {
  const [form, setForm] = useState({ language: 'python', role: 'Backend Engineer', difficulty: 'medium' });
  const [session, setSession] = useState(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [runResult, setRunResult] = useState(null);
  const [submission, setSubmission] = useState(null);
  const sessions = useAsync(() => api.listCodingSessions(), []);

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSubmission(null);
    setRunResult(null);
    try {
      const data = await api.createCodingSession(form);
      setSession(data);
      setCode(data.starter_code || '');
      sessions.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function open(item) {
    setBusy(true);
    setError(null);
    setSubmission(null);
    setRunResult(null);
    try {
      const data = await api.getCodingSession(item.id);
      setSession(data);
      setCode(data.code || data.starter_code || '');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function run() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      setRunResult(await api.executeCodingCode(session.id, code));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      setSubmission(await api.submitCodingSolution(session.id, code));
      sessions.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!session) return;
    setError(null);
    try {
      await api.saveCodingCode(session.id, code);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <PageHeader title="Coding interview" description="Challenges run in an isolated container with no network and hard CPU, memory and time limits." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <div className="grid gap-6 xl:grid-cols-[280px_1fr]">
        <div className="space-y-4">
          <Card>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">New challenge</h2>
            <form className="space-y-3" onSubmit={create}>
              <select className={inputClass} aria-label="Language" value={form.language}
                onChange={(event) => setForm({ ...form, language: event.target.value })}>
                {LANGUAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              <input className={inputClass} aria-label="Role" value={form.role}
                onChange={(event) => setForm({ ...form, role: event.target.value })} />
              <select className={inputClass} aria-label="Difficulty" value={form.difficulty}
                onChange={(event) => setForm({ ...form, difficulty: event.target.value })}>
                <option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option>
              </select>
              <button className={`${buttonClass} w-full`} type="submit" disabled={busy}>{busy ? 'Preparing…' : 'Generate challenge'}</button>
            </form>
          </Card>
          <Card>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Sessions</h2>
            {sessions.loading ? <Spinner /> : sessions.data?.items?.length ? (
              <ul className="space-y-1">
                {sessions.data.items.map((item) => (
                  <li key={item.id}>
                    <button className="w-full rounded-lg px-2 py-2 text-left text-sm text-[#c7c2e0] hover:bg-[#20203f]" onClick={() => open(item)}>
                      <span className="block truncate font-medium">{item.title || 'Coding challenge'}</span>
                      <span className="text-[11px] text-[#7f7a9c]">{item.language} · {formatDate(item.created_at)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-[#8f89ad]">No sessions yet.</p>}
          </Card>
        </div>

        <div>
          {!session ? <Empty>Generate a challenge to open the editor.</Empty> : (
            <div className="space-y-4">
              <Card>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-white">{session.title}</h2>
                    <p className="text-xs text-[#8f89ad]">{session.language} · {session.difficulty} · {session.role}</p>
                  </div>
                  <Status status={session.status} />
                </div>
                <p className="mt-3 whitespace-pre-wrap text-sm text-[#c7c2e0]">{session.problem_statement}</p>
                {session.examples?.length > 0 && (
                  <div className="mt-3 rounded-lg bg-[#0e0e1f] p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#8f89ad]">Examples</p>
                    <pre className="mt-1 whitespace-pre-wrap text-xs text-[#b9b4d0]">{session.examples.join('\n\n')}</pre>
                  </div>
                )}
                {session.constraints?.length > 0 && (
                  <ul className="mt-3 list-disc pl-5 text-xs text-[#9a96b5]">{session.constraints.map((item, index) => <li key={index}>{item}</li>)}</ul>
                )}
                {session.sample_tests?.length > 0 && (
                  <details className="mt-3">
                    <summary className="cursor-pointer text-xs text-indigo-300">Visible sample tests</summary>
                    <div className="mt-2 space-y-2">
                      {session.sample_tests.map((test, index) => (
                        <pre key={index} className="whitespace-pre-wrap rounded bg-[#0e0e1f] p-2 text-xs text-[#b9b4d0]">
                          {test.name}: input {test.input || '(empty)'} → {test.expected_output}
                        </pre>
                      ))}
                    </div>
                  </details>
                )}
              </Card>

              <Card className="overflow-hidden p-0">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#24244a] px-4 py-2">
                  <span className="text-sm font-semibold text-white">Solution</span>
                  <div className="flex flex-wrap gap-2">
                    <button className={ghostButtonClass} onClick={save} disabled={busy || session.status === 'completed'}>Save</button>
                    <button className={ghostButtonClass} onClick={run} disabled={busy || session.status === 'completed'}>{busy ? 'Running…' : 'Run samples'}</button>
                    <button className={buttonClass} onClick={submit} disabled={busy || session.status === 'completed'}>{busy ? 'Working…' : 'Submit'}</button>
                  </div>
                </div>
                <div className="h-[420px]">
                  <Editor
                    height="100%"
                    language={MONACO_LANGUAGE[session.language]}
                    theme="vs-dark"
                    value={code}
                    onChange={(value) => setCode(value || '')}
                    options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false, automaticLayout: true }}
                  />
                </div>
              </Card>

              <Card>
                <h3 className="text-sm font-semibold text-white">Execution</h3>
                {runResult ? <TestResults result={runResult} /> : <p className="mt-1 text-xs text-[#8f89ad]">Run the visible samples to check your solution. Submissions also run hidden tests.</p>}
                {submission && (
                  <div className="mt-4 rounded-lg bg-[#141c35] p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold text-white">Evaluation</p>
                      <span className="text-lg font-bold text-indigo-200">{submission.evaluation?.overall_score}/100</span>
                    </div>
                    <p className="mt-1 text-sm text-[#c7c2e0]">{submission.evaluation?.verdict}</p>
                    <div className="mt-3 grid gap-2 sm:grid-cols-2">
                      {[
                        ['Correctness', submission.evaluation?.correctness_score],
                        ['Edge cases', submission.evaluation?.edge_cases_score],
                        ['Complexity', submission.evaluation?.complexity_score],
                        ['Readability', submission.evaluation?.readability_score],
                        ['Maintainability', submission.evaluation?.maintainability_score],
                        ['Algorithm', submission.evaluation?.algorithm_score],
                      ].map(([label, value]) => <p key={label} className="text-xs text-[#9a96b5]">{label}: <span className="text-white">{value}/10</span></p>)}
                    </div>
                    {submission.evaluation?.time_complexity && (
                      <p className="mt-2 text-xs text-[#9a96b5]">Time {submission.evaluation.time_complexity} · Space {submission.evaluation.space_complexity}</p>
                    )}
                    {submission.evaluation?.improvements?.length > 0 && (
                      <ul className="mt-3 list-disc pl-5 text-xs text-[#b9b4d0]">{submission.evaluation.improvements.map((item, index) => <li key={index}>{item}</li>)}</ul>
                    )}
                    <TestResults result={{ results: submission.tests }} />
                  </div>
                )}
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}