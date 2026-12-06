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
const Plans = lazy(() => import('./Plans'));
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
  ['plans', 'Plans & usage'],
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
  plans: Plans,
  notifications: Notifications,
  settings: Settings,
  admin: Admin,
};

export default function PlatformLayout() {
  const { user, logout } = useAuth();
  const route = useAppRoute();
  const Page = PAGES[route.section] || Dashboard;

  return (
    <div className="min-h-dvh bg-[#0b0b18] text-[#e5e2f3] lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="border-b border-[#20203f] bg-[#111124] lg:min-h-dvh lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-4 py-4 lg:block">
          <a href="#/dashboard" className="flex items-center gap-2.5 no-underline">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-sm font-black text-white">L</span>
            <span>
              <span className="block text-sm font-bold text-white">Laycall</span>
              <span className="block text-[10px] text-indigo-300">Career platform</span>
            </span>
          </a>
          <button className="text-xs text-[#9a96b5] hover:text-white lg:mt-4 lg:hidden" onClick={logout}>Sign out</button>
        </div>
        <nav aria-label="Platform navigation" className="flex gap-1 overflow-x-auto px-2 pb-2 lg:flex-col lg:overflow-visible lg:px-3 lg:pb-0">
          {NAV.map(([id, label]) => (
            <a key={id} href={`#/${id}`} aria-current={route.section === id ? 'page' : undefined}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${route.section === id ? 'bg-[#2a2450] text-white' : 'text-[#b4aecd] hover:bg-[#1c1c38]'}`}>
              {label}
            </a>
          ))}
          <a href="#/interviews" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm text-[#b4aecd] hover:bg-[#1c1c38]">Mock interview</a>
          <a href="#/hr" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm text-[#b4aecd] hover:bg-[#1c1c38]">HR practice</a>
          {user?.is_admin && (
            <a href="#/admin" aria-current={route.section === 'admin' ? 'page' : undefined}
              className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm ${route.section === 'admin' ? 'bg-[#2a2450] text-white' : 'text-[#b4aecd] hover:bg-[#1c1c38]'}`}>
              Administration
            </a>
          )}
        </nav>
        <div className="hidden border-t border-[#20203f] px-4 py-4 lg:block">
          <p className="truncate text-sm font-medium text-white">{user?.display_name}</p>
          <p className="truncate text-[11px] text-[#7f7a9c]">{user?.email}</p>
          {user && !user.email_verified && <p className="mt-1 text-[11px] text-amber-300">Email unverified</p>}
          <button className="mt-3 text-xs text-[#9a96b5] hover:text-white" onClick={logout}>Sign out</button>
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