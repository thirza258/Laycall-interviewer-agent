import { useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Score, Spinner, Status, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

export default function Assessments() {
  const [form, setForm] = useState({ role: 'Backend Engineer', seniority: 'mid', assessment_type: 'mixed', question_count: 8 });
  const [assessment, setAssessment] = useState(null);
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const list = useAsync(() => api.listAssessments(), []);

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const data = await api.createAssessment({ ...form, question_count: Number(form.question_count) });
      setAssessment(data);
      setAnswers({});
      list.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function open(item) {
    setAssessment(item);
    setAnswers({});
    setResult(null);
    setError(null);
  }

  async function submit() {
    if (!assessment) return;
    setBusy(true);
    setError(null);
    try {
      const answersPayload = assessment.questions.map((question) => ({
        question_id: question.id,
        response: answers[question.id] || '',
      })).filter((answer) => answer.response.trim());
      const data = await api.submitAssessment(assessment.id, answersPayload);
      setResult(data);
      list.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function showResult(item) {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.getAssessmentResults(item.id));
      setAssessment(item);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="Skill assessments" description="Structured practice from a reviewed question bank. Results are coaching signals, not a certified qualification." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <div className="grid gap-6 xl:grid-cols-[320px_1fr]">
        <div className="space-y-4">
          <Card>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[#a3a3a3]">New assessment</h2>
            <form className="space-y-3" onSubmit={create}>
              <input className={inputClass} required value={form.role} aria-label="Role"
                onChange={(event) => setForm({ ...form, role: event.target.value })} />
              <select className={inputClass} aria-label="Seniority" value={form.seniority}
                onChange={(event) => setForm({ ...form, seniority: event.target.value })}>
                {['intern', 'junior', 'mid', 'senior', 'lead'].map((level) => <option key={level} value={level}>{level}</option>)}
              </select>
              <select className={inputClass} aria-label="Assessment type" value={form.assessment_type}
                onChange={(event) => setForm({ ...form, assessment_type: event.target.value })}>
                <option value="mixed">Mixed</option>
                <option value="multiple_choice">Multiple choice</option>
                <option value="short_answer">Short answer</option>
                <option value="scenario">Scenario</option>
              </select>
              <input className={inputClass} type="number" min="5" max="15" aria-label="Question count"
                value={form.question_count} onChange={(event) => setForm({ ...form, question_count: event.target.value })} />
              <button className={`${buttonClass} w-full`} type="submit" disabled={busy}>{busy ? 'Building…' : 'Start assessment'}</button>
            </form>
          </Card>
          <Card>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-[#a3a3a3]">Previous</h2>
            {list.loading ? <Spinner /> : list.data?.length ? (
              <ul className="space-y-1">
                {list.data.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-2 rounded-lg px-2 py-2 hover:bg-[#2f2f2f]">
                    <button className="min-w-0 text-left" onClick={() => open(item)}>
                      <span className="block truncate text-sm text-white">{item.role} · {item.seniority}</span>
                      <span className="text-[11px] text-[#7a7a7a]">{formatDate(item.started_at)}</span>
                    </button>
                    <div className="flex items-center gap-1">
                      <Status status={item.status} />
                      {item.status === 'completed' && <button className="text-[11px] text-violet-300" onClick={() => showResult(item)}>Results</button>}
                    </div>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-[#8f8f8f]">No assessments yet.</p>}
          </Card>
        </div>

        <div>
          {!assessment ? <Empty>Start an assessment to answer questions.</Empty> : (
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="text-lg font-semibold text-white">{assessment.role} · {assessment.seniority}</h2>
                  <p className="text-xs text-[#8f8f8f]">{assessment.questions.length} questions · {assessment.assessment_type}</p>
                </div>
                <Status status={assessment.status} />
              </div>

              {result ? (
                <div className="mt-5 space-y-4">
                  <div className="flex items-center justify-between rounded-lg bg-[#242424] p-4">
                    <div>
                      <p className="text-xs uppercase tracking-wide text-violet-200">Score</p>
                      <p className="text-3xl font-bold text-white">{result.score}/100</p>
                    </div>
                    <p className="text-xs text-[#a3a3a3]">Confidence {Math.round((result.confidence || 0) * 100)}%</p>
                  </div>
                  <div className="space-y-3">
                    {result.competency_scores.map((item) => <Score key={item.competency} label={item.competency} value={item.score} />)}
                  </div>
                  {result.weak_areas.length > 0 && (
                    <div><p className="text-sm font-semibold text-white">Weak areas</p><p className="mt-1 text-sm text-amber-300">{result.weak_areas.join(' · ')}</p></div>
                  )}
                  {result.next_steps.length > 0 && (
                    <div><p className="text-sm font-semibold text-white">Next steps</p><ul className="mt-1 list-disc pl-5 text-sm text-[#d4d4d4]">{result.next_steps.map((step, index) => <li key={index}>{step}</li>)}</ul></div>
                  )}
                  <p className="rounded-lg bg-[#242424] p-3 text-xs text-[#a3a3a3]">{result.disclaimer}</p>
                  <button className={ghostButtonClass} onClick={() => { setResult(null); setAssessment(null); }}>Start another</button>
                </div>
              ) : assessment.status === 'completed' ? (
                <div className="mt-4"><Notice kind="info">This assessment is complete.</Notice><button className={`${buttonClass} mt-3`} onClick={() => showResult(assessment)}>View results</button></div>
              ) : (
                <div className="mt-5 space-y-5">
                  {assessment.questions.map((question) => (
                    <div key={question.id} className="rounded-lg border border-[#333333] bg-[#242424] p-4">
                      <p className="text-xs uppercase tracking-wide text-[#8f8f8f]">{question.sequence}. {question.competency} · {question.question_type.replace('_', ' ')}</p>
                      <p className="mt-2 text-sm font-medium text-white">{question.question}</p>
                      {question.options?.length > 0 ? (
                        <div className="mt-3 space-y-1.5">
                          {question.options.map((option) => (
                            <label key={option} className="flex items-center gap-2 text-sm text-[#d4d4d4]">
                              <input type="radio" name={`q-${question.id}`} value={option}
                                checked={answers[question.id] === option}
                                onChange={() => setAnswers({ ...answers, [question.id]: option })} />
                              {option}
                            </label>
                          ))}
                        </div>
                      ) : (
                        <textarea className={`${inputClass} mt-3`} rows={3} placeholder="Your answer…"
                          value={answers[question.id] || ''}
                          onChange={(event) => setAnswers({ ...answers, [question.id]: event.target.value })} />
                      )}
                    </div>
                  ))}
                  <button className={buttonClass} onClick={submit} disabled={busy}>{busy ? 'Scoring…' : 'Submit assessment'}</button>
                </div>
              )}
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}