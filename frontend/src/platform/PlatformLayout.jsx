import { Suspense, lazy } from 'react';
import { useAuth } from '../auth/AuthContext';
import useAppRoute from '../hooks/useAppRoute';
import { Spinner } from './ui';

const Dashboard = lazy(() => import('./Dashboard'));
const History = lazy(() => import('./History'));
const ResumeLibrary = lazy(() => import('./ResumeLibrary'));
const Coaching = lazy(() => import('./Coaching'));
const Performance = lazy(() => import('./Performance'));
const CodingLab = lazy(() => import('./CodingLab'));
const SystemDesign = lazy(() => import('./SystemDesign'));
const VoicePractice = lazy(() => import('./VoicePractice'));
const Career = lazy(() => import('./Career'));
const Assessments = lazy(() => import('./Assessments'));
const Organizations = lazy(() => import('./Organizations'));
const Notifications = lazy(() => import('./Notifications'));
const Settings = lazy(() => import('./Settings'));
const Admin = lazy(() => import('./Admin'));

const NAV = [
  ['dashboard', 'Dashboard'],
  ['history', 'Interview history'],
  ['resumes', 'Resumes'],
  ['coaching', 'AI career coach'],
  ['performance', 'Performance'],
  ['coding', 'Coding lab'],
  ['design', 'System design'],
  ['voice', 'Voice practice'],
  ['career', 'Career roadmap'],
  ['assessments', 'Assessments'],
  ['organizations', 'Organizations'],
  ['notifications', 'Notifications'],
  ['settings', 'Settings'],
];

const PAGES = {
  dashboard: Dashboard,
  history: History,
  resumes: ResumeLibrary,
  coaching: Coaching,
  performance: Performance,
  coding: CodingLab,
  design: SystemDesign,
  voice: VoicePractice,
  career: Career,
  assessments: Assessments,
  organizations: Organizations,
  notifications: Notifications,
  settings: Settings,
  admin: Admin,
};

export default function PlatformLayout() {
  const { user, logout } = useAuth();
  const route = useAppRoute();
  const Page = PAGES[route.section] || Dashboard;

  return (
    <div className="min-h-dvh bg-[#111111] text-[#ededed] lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="border-b border-[#2f2f2f] bg-[#191919] lg:min-h-dvh lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-4 py-4 lg:block">
          <a href="#/dashboard" className="flex items-center gap-2.5 no-underline">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-white text-sm font-black text-neutral-900">L</span>
            <span>
              <span className="block text-sm font-bold text-white">Laycall</span>
              <span className="block text-[10px] text-violet-300">Career platform</span>
            </span>
          </a>
          <button className="text-xs text-[#a3a3a3] hover:text-white lg:mt-4 lg:hidden" onClick={logout}>Sign out</button>
        </div>
        <nav aria-label="Platform navigation" className="flex gap-1 overflow-x-auto px-2 pb-2 lg:flex-col lg:overflow-visible lg:px-3 lg:pb-0">
          {NAV.map(([id, label]) => (
            <a key={id} href={`#/${id}`} aria-current={route.section === id ? 'page' : undefined}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${route.section === id ? 'bg-[#3a3a3a] text-white' : 'text-[#b8b8b8] hover:bg-[#2a2a2a]'}`}>
              {label}
            </a>
          ))}
          <a href="#/interviews" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm text-[#b8b8b8] hover:bg-[#2a2a2a]">Mock interview</a>
          <a href="#/hr" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm text-[#b8b8b8] hover:bg-[#2a2a2a]">HR practice</a>
          {user?.is_admin && (
            <a href="#/admin" aria-current={route.section === 'admin' ? 'page' : undefined}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm ${route.section === 'admin' ? 'bg-[#3a3a3a] text-white' : 'text-[#b8b8b8] hover:bg-[#2a2a2a]'}`}>
              Administration
            </a>
          )}
        </nav>
        <div className="hidden border-t border-[#2f2f2f] px-4 py-4 lg:block">
          <p className="truncate text-sm font-medium text-white">{user?.display_name}</p>
          <p className="truncate text-[11px] text-[#7a7a7a]">{user?.email}</p>
          <button className="mt-3 text-xs text-[#a3a3a3] hover:text-white" onClick={logout}>Sign out</button>
        </div>
      </aside>

      <main className="min-w-0 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <Suspense fallback={<Spinner label="Loading workspace…" />}>
          <Page />
        </Suspense>
      </main>
    </div>
  );
}