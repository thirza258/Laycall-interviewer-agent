/* eslint-disable react-refresh/only-export-components */
import { useCallback, useEffect, useRef, useState } from 'react';

export const inputClass = 'w-full rounded-lg border border-[#333355] bg-[#12122a] px-3 py-2 text-sm text-white placeholder:text-[#666] focus:border-indigo-500 focus:outline-none';
export const buttonClass = 'rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-500 disabled:cursor-not-allowed disabled:bg-[#333] disabled:text-[#777]';
export const ghostButtonClass = 'rounded-lg border border-[#34345a] bg-transparent px-3 py-1.5 text-xs font-medium text-[#c7c2e0] hover:bg-[#20203f] disabled:opacity-50';

export function PageHeader({ title, description, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-white">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-[#9a96b5]">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ children, className = '' }) {
  return <div className={`rounded-xl border border-[#24244a] bg-[#12122a] p-5 ${className}`}>{children}</div>;
}

export function Notice({ kind = 'error', children }) {
  if (!children) return null;
  const styles = {
    error: 'bg-[#2d1111] text-red-300',
    success: 'bg-[#10261d] text-emerald-300',
    info: 'bg-[#141c35] text-indigo-200',
  };
  return <p role={kind === 'error' ? 'alert' : 'status'} className={`rounded-lg px-3 py-2 text-sm ${styles[kind]}`}>{children}</p>;
}

export function Field({ label, hint, children }) {
  return (
    <label className="flex flex-col gap-1.5 text-sm text-[#cfcbe4]">
      <span>{label}</span>
      {children}
      {hint && <span className="text-[11px] text-[#7f7a9c]">{hint}</span>}
    </label>
  );
}

export function Status({ status }) {
  const colors = {
    completed: 'bg-emerald-500/20 text-emerald-300',
    evaluated: 'bg-emerald-500/20 text-emerald-300',
    in_progress: 'bg-blue-500/20 text-blue-300',
    pending: 'bg-amber-500/20 text-amber-300',
    failed: 'bg-red-500/20 text-red-300',
    cancelled: 'bg-[#333] text-[#aaa]',
    active: 'bg-blue-500/20 text-blue-300',
    ok: 'bg-emerald-500/20 text-emerald-300',
  };
  return (
    <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${colors[status] || 'bg-[#2a2a4a] text-[#bbb]'}`}>
      {String(status || 'unknown').replaceAll('_', ' ')}
    </span>
  );
}

export function Score({ value, max = 100, label }) {
  const percent = value == null ? 0 : Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs text-[#9a96b5]">
        <span>{label}</span>
        <span className="font-semibold text-white">{value == null ? '—' : `${value}${max === 10 ? '/10' : '%'}`}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-[#24244a]">
        <div className="h-full rounded-full bg-indigo-500" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function Empty({ children }) {
  return <p className="rounded-xl border border-dashed border-[#2e2e52] px-5 py-10 text-center text-sm text-[#8f89ad]">{children}</p>;
}

export function Spinner({ label = 'Loading…' }) {
  return <div role="status" className="flex items-center gap-2 py-8 text-sm text-[#9a96b5]"><span className="h-4 w-4 animate-spin rounded-full border-2 border-indigo-500 border-t-transparent" />{label}</div>;
}

export function useAsync(loader, deps = []) {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const loaderRef = useRef(loader);
  useEffect(() => {
    loaderRef.current = loader;
  });
  const reload = useCallback(async () => {
    setState((current) => ({ ...current, loading: true, error: null }));
    try {
      const data = await loaderRef.current();
      setState({ loading: false, data, error: null });
      return data;
    } catch (error) {
      setState({ loading: false, data: null, error: error.message });
      return null;
    }
  }, []);
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await loaderRef.current();
        if (!cancelled) setState({ loading: false, data, error: null });
      } catch (error) {
        if (!cancelled) setState({ loading: false, data: null, error: error.message });
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { ...state, reload };
}

export function formatDate(value, withTime = false) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString(undefined, withTime
    ? { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }
    : { year: 'numeric', month: 'short', day: 'numeric' });
}

export function Radar({ items, size = 260 }) {
  const data = (items || []).slice(0, 8);
  if (data.length < 3) return <p className="text-sm text-[#8f89ad]">At least three assessed competencies are needed for a radar chart.</p>;
  const center = size / 2;
  const radius = size * 0.36;
  const point = (index, ratio) => {
    const angle = (Math.PI * 2 * index) / data.length - Math.PI / 2;
    return [center + Math.cos(angle) * radius * ratio, center + Math.sin(angle) * radius * ratio];
  };
  const polygon = data.map((item, index) => point(index, Math.max(0.08, Math.min(1, (item.average_score || item.score || 0) / 5))).join(',')).join(' ');
  const grid = [0.25, 0.5, 0.75, 1].map((ratio) => (
    <polygon key={ratio} points={data.map((_, index) => point(index, ratio).join(',')).join(' ')}
      fill="none" stroke="#2a2a4a" strokeWidth="1" />
  ));
  return (
    <svg viewBox={`0 0 ${size} ${size}`} role="img" aria-label="Competency radar" className="mx-auto max-w-full">
      {grid}
      {data.map((item, index) => {
        const [x, y] = point(index, 1.16);
        return <text key={item.competency} x={x} y={y} fill="#9a96b5" fontSize="9" textAnchor="middle">{item.competency.slice(0, 16)}</text>;
      })}
      <polygon points={polygon} fill="rgba(99,102,241,0.3)" stroke="#818cf8" strokeWidth="2" />
      {data.map((item, index) => {
        const [x, y] = point(index, Math.max(0.08, Math.min(1, (item.average_score || item.score || 0) / 5)));
        return <circle key={item.competency} cx={x} cy={y} r="3" fill="#c7d2fe" />;
      })}
    </svg>
  );
}