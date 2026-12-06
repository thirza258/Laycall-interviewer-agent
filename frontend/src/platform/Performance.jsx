import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Radar, Score, Spinner, formatDate, useAsync } from './ui';

export default function Performance() {
  const state = useAsync(() => api.getPerformance(), []);
  if (state.loading) return <Spinner label="Loading performance history…" />;
  if (state.error) return <Notice>{state.error}</Notice>;
  const data = state.data;

  return (
    <div>
      <PageHeader title="Performance" description="Compare interviews over time. Scores are only shown where evidence exists." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ['Reports', data.interviews_completed],
          ['Average', data.average_score != null ? `${data.average_score}%` : '—'],
          ['Technical', data.technical_average != null ? `${data.technical_average}%` : '—'],
          ['Communication', data.communication_average != null ? `${data.communication_average}%` : '—'],
        ].map(([label, value]) => (
          <Card key={label}>
            <p className="text-xs uppercase tracking-wider text-[#8f89ad]">{label}</p>
            <p className="mt-2 text-3xl font-bold text-white">{value}</p>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">Competency radar</h2>
          <Radar items={data.competencies} />
        </Card>
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">Score trend</h2>
          {data.trend.length === 0 ? <Empty>No completed reports yet.</Empty> : (
            <div className="space-y-3">
              {data.trend.map((item) => (
                <div key={`${item.interview_id}-${item.date}`} className="rounded-lg bg-[#181832] p-3">
                  <div className="mb-2 flex justify-between text-xs text-[#9a96b5]">
                    <span>Interview #{item.interview_id}</span>
                    <span>{formatDate(item.date)}</span>
                  </div>
                  <div className="space-y-2">
                    <Score label="Overall" value={item.overall_score} />
                    <Score label="Technical" value={item.technical_score} />
                    <Score label="Communication" value={item.communication_score} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">Competencies</h2>
          {data.competencies.length === 0 ? <Empty>Complete evidence-based evaluations to see competencies.</Empty> : (
            <div className="space-y-3">
              {data.competencies.map((item) => (
                <div key={item.competency} className="rounded-lg bg-[#181832] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-white">{item.competency}</p>
                    <span className={`text-xs ${item.trend > 0 ? 'text-emerald-300' : item.trend < 0 ? 'text-red-300' : 'text-[#9a96b5]'}`}>
                      {item.trend > 0 ? `+${item.trend}` : item.trend} since first
                    </span>
                  </div>
                  <div className="mt-2"><Score label={`Average ${item.average_score}/5`} value={item.average_score} max={5} /></div>
                  <p className="mt-2 text-xs text-[#8f89ad]">Confidence {Math.round((item.confidence || 0) * 100)}% · {item.observations} observation(s)</p>
                  {item.missing_evidence?.length > 0 && (
                    <p className="mt-1 text-xs text-amber-300">Missing evidence: {item.missing_evidence.join('; ')}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">Milestones</h2>
          {data.milestones.length === 0 ? <Empty>No milestones yet.</Empty> : (
            <ol className="relative space-y-4 border-l border-[#2a2a4a] pl-5">
              {data.milestones.map((item) => (
                <li key={item.key}>
                  <span className="absolute -left-1.5 mt-1.5 h-3 w-3 rounded-full bg-indigo-500" />
                  <p className="text-sm font-semibold text-white">{item.title}</p>
                  <p className="text-xs text-[#9a96b5]">{item.description}</p>
                  <p className="mt-0.5 text-[11px] text-[#6f6a8e]">{formatDate(item.achieved_at)}</p>
                </li>
              ))}
            </ol>
          )}
          {Object.keys(data.improvements || {}).length > 0 && (
            <div className="mt-5 rounded-lg bg-[#141c35] p-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-indigo-200">Change since first report</p>
              <p className="mt-1 text-sm text-white">
                Overall {data.improvements.overall > 0 ? '+' : ''}{data.improvements.overall} ·
                Technical {data.improvements.technical > 0 ? '+' : ''}{data.improvements.technical} ·
                Communication {data.improvements.communication > 0 ? '+' : ''}{data.improvements.communication}
              </p>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}