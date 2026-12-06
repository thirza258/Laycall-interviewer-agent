import { useState } from 'react';
import * as api from '../api';
import {
  Card, Empty, Notice, PageHeader, Score, Spinner, Status, formatDate,
  ghostButtonClass, inputClass, useAsync,
} from './ui';

export default function History() {
  const [filters, setFilters] = useState({ status: '', interview_type: '', search: '', sort: 'created_desc' });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState(null);
  const list = useAsync(() => api.listInterviews({ ...filters, page, page_size: 10 }), [filters, page]);
  const detail = useAsync(async () => {
    if (!selected) return null;
    const [interview, results, evaluations] = await Promise.all([
      api.getInterview(selected),
      api.getInterviewResults(selected).catch(() => null),
      api.getEvaluations(selected).catch(() => ({ evaluations: [] })),
    ]);
    return { interview, results, evaluations: evaluations?.evaluations || [] };
  }, [selected]);

  async function remove(id) {
    if (!window.confirm('Delete this interview and its report? Resumes are kept in your library.')) return;
    setError(null);
    try {
      await api.deleteInterview(id);
      if (selected === id) setSelected(null);
      list.reload();
    } catch (err) {
      setError(err.message);
    }
  }

  const items = list.data?.items || [];
  const totalPages = Math.max(1, Math.ceil((list.data?.total || 0) / 10));

  return (
    <div>
      <PageHeader title="Interview history" description="Every session with its questions, evidence and report." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <Card className="mb-5">
        <div className="grid gap-3 md:grid-cols-4">
          <input className={inputClass} aria-label="Search interviews" placeholder="Search title, role, company or description"
            value={filters.search} onChange={(event) => { setPage(1); setFilters({ ...filters, search: event.target.value }); }} />
          <select className={inputClass} aria-label="Filter by type" value={filters.interview_type}
            onChange={(event) => { setPage(1); setFilters({ ...filters, interview_type: event.target.value }); }}>
            <option value="">All types</option>
            <option value="candidate">Candidate practice</option>
            <option value="hr">HR interviewer</option>
            <option value="coding">Coding</option>
            <option value="system_design">System design</option>
          </select>
          <select className={inputClass} aria-label="Filter by status" value={filters.status}
            onChange={(event) => { setPage(1); setFilters({ ...filters, status: event.target.value }); }}>
            <option value="">All statuses</option>
            {['pending', 'in_progress', 'completed', 'evaluated', 'cancelled', 'archived'].map((status) => (
              <option key={status} value={status}>{status.replace('_', ' ')}</option>
            ))}
          </select>
          <select className={inputClass} aria-label="Sort interviews" value={filters.sort}
            onChange={(event) => setFilters({ ...filters, sort: event.target.value })}>
            <option value="created_desc">Newest first</option>
            <option value="created_asc">Oldest first</option>
            <option value="completed_desc">Recently completed</option>
            <option value="score_desc">Highest score</option>
          </select>
        </div>
      </Card>

      {list.loading ? <Spinner /> : list.error ? <Notice>{list.error}</Notice> : items.length === 0 ? (
        <Empty>No interviews match these filters.</Empty>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <Card key={item.id} className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-[220px]">
                <p className="font-semibold text-white">{item.title || item.role || `Interview #${item.id}`}</p>
                <p className="mt-1 text-xs text-[#8f89ad]">
                  {item.company ? `${item.company} · ` : ''}{formatDate(item.created_at)} · {item.answered_count}/{item.question_count} answered
                </p>
              </div>
              <div className="flex items-center gap-3">
                {item.overall_score != null && <span className="text-sm font-semibold text-indigo-200">{item.overall_score}%</span>}
                <Status status={item.status} />
                {['pending', 'in_progress'].includes(item.status) && (
                  <a className={ghostButtonClass} href={`#/interviews/${item.id}`}>Continue</a>
                )}
                <button className={ghostButtonClass} onClick={() => setSelected(item.id)}>View</button>
                <button className={`${ghostButtonClass} text-red-300`} onClick={() => remove(item.id)}>Delete</button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="mt-5 flex items-center justify-between text-sm text-[#9a96b5]">
          <button className={ghostButtonClass} disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page} of {totalPages}</span>
          <button className={ghostButtonClass} disabled={page >= totalPages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60" onClick={() => setSelected(null)}>
          <div className="h-full w-full max-w-2xl overflow-y-auto border-l border-[#2a2a4a] bg-[#0e0e1f] p-6" onClick={(event) => event.stopPropagation()}>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-xl font-bold text-white">Interview report</h2>
              <button className={ghostButtonClass} onClick={() => setSelected(null)}>Close</button>
            </div>
            {detail.loading ? <Spinner /> : detail.error ? <Notice>{detail.error}</Notice> : detail.data && (
              <div className="space-y-5">
                <Card>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold text-white">{detail.data.interview.title || detail.data.interview.role || `Interview #${detail.data.interview.id}`}</p>
                      <p className="text-xs text-[#8f89ad]">{formatDate(detail.data.interview.created_at, true)}</p>
                    </div>
                    <Status status={detail.data.interview.status} />
                  </div>
                  {detail.data.interview.job_description && (
                    <details className="mt-3">
                      <summary className="cursor-pointer text-xs text-indigo-300">Job description</summary>
                      <p className="mt-2 whitespace-pre-wrap text-sm text-[#c7c2e0]">{detail.data.interview.job_description.raw_text}</p>
                    </details>
                  )}
                </Card>

                {detail.data.results?.overall_score != null ? (
                  <Card>
                    <h3 className="mb-4 text-lg font-semibold text-white">Scores</h3>
                    <div className="space-y-4">
                      <Score label="Overall" value={detail.data.results.overall_score} />
                      <Score label="Technical" value={detail.data.results.technical_score} />
                      <Score label="Communication" value={detail.data.results.communication_score} />
                    </div>
                    {['strengths', 'weaknesses', 'recommendations'].map((key) => (
                      detail.data.results[key]?.length > 0 && (
                        <div key={key} className="mt-5">
                          <h4 className="text-sm font-semibold capitalize text-white">{key}</h4>
                          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-[#b9b4d0]">
                            {detail.data.results[key].map((value, index) => <li key={index}>{value}</li>)}
                          </ul>
                        </div>
                      )
                    ))}
                  </Card>
                ) : (
                  <Notice kind="info">This interview has no final report yet. Continue it to finish the remaining questions.</Notice>
                )}

                {detail.data.results?.competencies?.length > 0 && (
                  <Card>
                    <h3 className="mb-3 text-lg font-semibold text-white">Competencies</h3>
                    <div className="space-y-4">
                      {detail.data.results.competencies.map((item) => (
                        <div key={`${item.competency}-${item.score}`} className="rounded-lg bg-[#181832] p-3">
                          <div className="flex items-center justify-between gap-2">
                            <p className="text-sm font-semibold text-white">{item.competency}</p>
                            <span className="text-xs text-indigo-200">{item.score}/5 · confidence {Math.round((item.confidence || 0) * 100)}%</span>
                          </div>
                          {item.evidence?.map((evidence, index) => (
                            <p key={index} className="mt-2 text-xs text-[#9a96b5]">
                              “{evidence.answer_excerpt}” — {evidence.assessment}
                            </p>
                          ))}
                          {item.missing_evidence?.length > 0 && (
                            <p className="mt-2 text-xs text-amber-300">Missing: {item.missing_evidence.join('; ')}</p>
                          )}
                          {item.recommendation && <p className="mt-2 text-xs text-indigo-200">{item.recommendation}</p>}
                        </div>
                      ))}
                    </div>
                  </Card>
                )}

                {detail.data.evaluations.length > 0 && (
                  <Card>
                    <h3 className="mb-3 text-lg font-semibold text-white">Answer evaluations</h3>
                    <div className="space-y-3">
                      {detail.data.evaluations.map((item) => (
                        <div key={item.id} className="rounded-lg bg-[#181832] p-3 text-sm">
                          <p className="font-medium text-white">{item.competency}</p>
                          <p className="text-xs text-[#9a96b5]">Score {item.score}/5 · confidence {Math.round((item.confidence || 0) * 100)}%</p>
                          {item.recommendation && <p className="mt-1 text-xs text-indigo-200">{item.recommendation}</p>}
                        </div>
                      ))}
                    </div>
                  </Card>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}