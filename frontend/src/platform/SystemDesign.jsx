import { useRef, useState } from 'react';
import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Spinner, Status, buttonClass, formatDate, ghostButtonClass, inputClass, useAsync } from './ui';

const PALETTE = [
  ['client', 'Client'], ['api_gateway', 'API gateway'], ['load_balancer', 'Load balancer'],
  ['service', 'Service'], ['database', 'Database'], ['cache', 'Cache'], ['queue', 'Queue'],
  ['object_storage', 'Object storage'], ['external_service', 'External service'],
  ['cdn', 'CDN'], ['monitoring', 'Monitoring'],
];
let nodeSequence = 0;
const nextNodeId = () => `n-${++nodeSequence}`;
const nextEdgeId = () => `e-${++nodeSequence}`;

const COLORS = {
  client: '#6366f1', api_gateway: '#8b5cf6', load_balancer: '#0ea5e9',
  service: '#22c55e', database: '#f59e0b', cache: '#ef4444', queue: '#ec4899',
  object_storage: '#14b8a6', external_service: '#a3a3a3', cdn: '#84cc16', monitoring: '#f97316',
};

export default function SystemDesign() {
  const [form, setForm] = useState({ problem: '', role: 'Backend Engineer' });
  const [session, setSession] = useState(null);
  const [diagram, setDiagram] = useState({ nodes: [], edges: [] });
  const [selected, setSelected] = useState(null);
  const [connectFrom, setConnectFrom] = useState(null);
  const [drag, setDrag] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [question, setQuestion] = useState(null);
  const canvas = useRef(null);
  const sessions = useAsync(() => api.listDesignSessions(), []);

  function addNode(type) {
    const node = {
      id: nextNodeId(),
      type,
      label: PALETTE.find(([value]) => value === type)?.[1] || type,
      description: '',
      x: 30 + (diagram.nodes.length % 5) * 150,
      y: 30 + Math.floor(diagram.nodes.length / 5) * 100,
    };
    setDiagram((current) => ({ ...current, nodes: [...current.nodes, node] }));
    setSelected(node.id);
  }

  function nodeAt(event, node) {
    const rect = canvas.current.getBoundingClientRect();
    return [event.clientX - rect.left - node.x, event.clientY - rect.top - node.y];
  }

  function onPointerDown(event, node) {
    if (connectFrom) {
      if (connectFrom === node.id) { setConnectFrom(null); return; }
      setDiagram((current) => ({
        ...current,
        edges: [...current.edges, {
          id: nextEdgeId(),
          source: connectFrom,
          target: node.id,
          label: '',
        }],
      }));
      setConnectFrom(null);
      return;
    }
    const [dx, dy] = nodeAt(event, node);
    setDrag({ id: node.id, dx, dy });
    setSelected(node.id);
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function onPointerMove(event) {
    if (!drag) return;
    const rect = canvas.current.getBoundingClientRect();
    const x = Math.max(0, Math.min(rect.width - 130, event.clientX - rect.left - drag.dx));
    const y = Math.max(0, Math.min(rect.height - 56, event.clientY - rect.top - drag.dy));
    setDiagram((current) => ({
      ...current,
      nodes: current.nodes.map((node) => node.id === drag.id ? { ...node, x, y } : node),
    }));
  }

  function updateSelected(patch) {
    setDiagram((current) => ({
      ...current,
      nodes: current.nodes.map((node) => node.id === selected ? { ...node, ...patch } : node),
    }));
  }

  function removeSelected() {
    setDiagram((current) => ({
      nodes: current.nodes.filter((node) => node.id !== selected),
      edges: current.edges.filter((edge) => edge.source !== selected && edge.target !== selected),
    }));
    setSelected(null);
  }

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const data = await api.createDesignSession(form);
      setSession(data);
      setDiagram({ nodes: [], edges: [] });
      setAnalysis(null);
      setQuestion(null);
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
    try {
      const data = await api.getDesignSession(item.id);
      setSession(data);
      setDiagram({ nodes: data.diagram?.nodes || [], edges: data.diagram?.edges || [] });
      setAnalysis(data.analysis);
      setQuestion(null);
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
      const data = await api.updateDesignSession(session.id, { diagram, notes: session.notes || undefined });
      setSession(data);
      return data;
    } catch (err) {
      setError(err.message);
    }
  }

  async function analyze() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      await save();
      setAnalysis(await api.analyzeDesignSession(session.id));
      sessions.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function askNext() {
    if (!session) return;
    setBusy(true);
    setError(null);
    try {
      await save();
      setQuestion(await api.nextDesignQuestion(session.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const nodeById = Object.fromEntries(diagram.nodes.map((node) => [node.id, node]));
  const current = diagram.nodes.find((node) => node.id === selected);

  return (
    <div>
      <PageHeader title="System design studio" description="Sketch an architecture, then get requirement-aware feedback and deeper follow-up questions." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}

      <div className="grid gap-6 xl:grid-cols-[300px_1fr]">
        <div className="space-y-4">
          <Card>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">New design</h2>
            <form className="space-y-3" onSubmit={create}>
              <textarea className={inputClass} rows={3} required minLength={10} placeholder="Design a URL shortener for 100M links…"
                value={form.problem} onChange={(event) => setForm({ ...form, problem: event.target.value })} />
              <input className={inputClass} value={form.role} aria-label="Role"
                onChange={(event) => setForm({ ...form, role: event.target.value })} />
              <button className={`${buttonClass} w-full`} type="submit" disabled={busy}>{busy ? 'Opening…' : 'Start design'}</button>
            </form>
          </Card>
          <Card>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Sessions</h2>
            {sessions.loading ? <Spinner /> : sessions.data?.items?.length ? (
              <ul className="space-y-2">
                {sessions.data.items.map((item) => (
                  <li key={item.id}>
                    <button className="w-full rounded-lg px-2 py-2 text-left hover:bg-[#20203f]" onClick={() => open(item)}>
                      <span className="block truncate text-sm text-white">{item.problem}</span>
                      <span className="text-[11px] text-[#7f7a9c]">{formatDate(item.created_at)} {item.score != null ? `· ${item.score}/100` : ''}</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-[#8f89ad]">No designs yet.</p>}
          </Card>
        </div>

        <div>
          {!session ? <Empty>Start a system design session to open the canvas.</Empty> : (
            <div className="space-y-4">
              <Card>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-white">{session.problem}</h2>
                    <p className="text-xs text-[#8f89ad]">{session.role || 'System design'} · {formatDate(session.created_at)}</p>
                  </div>
                  <Status status={session.status} />
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {PALETTE.map(([type, label]) => (
                    <button key={type} className={ghostButtonClass} onClick={() => addNode(type)}>{label}</button>
                  ))}
                  <button className={`${ghostButtonClass} ${connectFrom ? 'border-indigo-400 text-indigo-200' : ''}`}
                    onClick={() => setConnectFrom(connectFrom ? null : selected)} disabled={!selected}>
                    {connectFrom ? 'Select target…' : 'Connect from selected'}
                  </button>
                </div>
              </Card>

              <div ref={canvas} className="relative h-[520px] overflow-hidden rounded-xl border border-[#24244a] bg-[#0c0c1c]"
                onPointerMove={onPointerMove} onPointerUp={() => setDrag(null)} onPointerLeave={() => setDrag(null)}>
                <svg className="pointer-events-none absolute inset-0 h-full w-full">
                  <defs>
                    <marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
                      <path d="M0,0 L0,6 L9,3 z" fill="#6366f1" />
                    </marker>
                  </defs>
                  {diagram.edges.map((edge) => {
                    const source = nodeById[edge.source];
                    const target = nodeById[edge.target];
                    if (!source || !target) return null;
                    return (
                      <line key={edge.id} x1={source.x + 60} y1={source.y + 24} x2={target.x + 60} y2={target.y + 24}
                        stroke="#6366f1" strokeWidth="2" markerEnd="url(#arrow)" />
                    );
                  })}
                </svg>
                {diagram.nodes.map((node) => (
                  <div key={node.id} role="button" tabIndex={0}
                    className={`absolute w-[120px] cursor-grab rounded-lg border px-3 py-2 text-center text-xs font-semibold text-white shadow-lg ${selected === node.id ? 'border-indigo-300 ring-2 ring-indigo-500/40' : 'border-[#3a3a64]'}`}
                    style={{ left: node.x, top: node.y, background: COLORS[node.type] }}
                    onPointerDown={(event) => onPointerDown(event, node)}
                    onKeyDown={(event) => { if (event.key === 'Enter') setSelected(node.id); }}>
                    {node.label}
                  </div>
                ))}
                {diagram.nodes.length === 0 && <p className="absolute inset-0 flex items-center justify-center text-sm text-[#6f6a8e]">Add components from the palette above.</p>}
              </div>

              {current && (
                <Card>
                  <div className="grid gap-3 md:grid-cols-2">
                    <label className="text-sm text-[#cfcbe4]">Label
                      <input className={`${inputClass} mt-1`} value={current.label} onChange={(event) => updateSelected({ label: event.target.value })} />
                    </label>
                    <label className="text-sm text-[#cfcbe4]">Description
                      <input className={`${inputClass} mt-1`} value={current.description || ''} onChange={(event) => updateSelected({ description: event.target.value })} />
                    </label>
                  </div>
                  <div className="mt-3 flex gap-2">
                    <button className={ghostButtonClass} onClick={removeSelected}>Delete component</button>
                  </div>
                </Card>
              )}

              <div className="flex flex-wrap gap-2">
                <button className={buttonClass} onClick={analyze} disabled={busy || diagram.nodes.length === 0}>{busy ? 'Reviewing…' : 'Review architecture'}</button>
                <button className={ghostButtonClass} onClick={askNext} disabled={busy || diagram.nodes.length === 0}>Ask a follow-up question</button>
                <button className={ghostButtonClass} onClick={save} disabled={busy}>Save diagram</button>
              </div>

              {question && (
                <Card>
                  <p className="text-xs font-semibold uppercase tracking-wide text-indigo-300">Next question</p>
                  <p className="mt-1 text-sm text-white">{question.question}</p>
                  {question.rationale && <p className="mt-1 text-xs text-[#8f89ad]">{question.rationale}</p>}
                </Card>
              )}

              {analysis && (
                <Card>
                  <div className="flex items-center justify-between">
                    <h3 className="text-lg font-semibold text-white">Design review</h3>
                    <span className="text-2xl font-bold text-indigo-200">{analysis.score}/100</span>
                  </div>
                  {analysis.assumptions?.length > 0 && (
                    <p className="mt-2 text-xs text-[#9a96b5]">Assumptions: {analysis.assumptions.join(' · ')}</p>
                  )}
                  <div className="mt-4 grid gap-3 md:grid-cols-2">
                    {['strengths', 'weaknesses', 'missing_components', 'bottlenecks', 'failure_scenarios', 'improvements', 'alternatives'].map((key) => (
                      analysis[key]?.length > 0 && (
                        <div key={key} className="rounded-lg bg-[#181832] p-3">
                          <p className="text-xs font-semibold uppercase tracking-wide text-[#9a96b5]">{key.replaceAll('_', ' ')}</p>
                          <ul className="mt-1 list-disc pl-4 text-xs text-[#c7c2e0]">{analysis[key].map((item, index) => <li key={index}>{item}</li>)}</ul>
                        </div>
                      )
                    ))}
                  </div>
                  {analysis.follow_up_questions?.length > 0 && (
                    <div className="mt-4">
                      <p className="text-xs font-semibold uppercase tracking-wide text-indigo-300">Follow-ups to prepare</p>
                      <ul className="mt-1 list-disc pl-5 text-sm text-[#c7c2e0]">{analysis.follow_up_questions.map((item, index) => <li key={index}>{item}</li>)}</ul>
                    </div>
                  )}
                </Card>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}