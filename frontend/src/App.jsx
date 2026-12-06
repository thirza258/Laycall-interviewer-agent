import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import LeftSidebar from './components/LeftSidebar';
import ChatArea from './components/ChatArea';
import RightSidebar from './components/RightSidebar';
import * as api from './api';
import useAppRoute from './hooks/useAppRoute';
import { AuthProvider, useAuth } from './auth/AuthContext';
import AuthScreen from './auth/AuthScreen';
import PlatformLayout from './platform/PlatformLayout';
import { Spinner } from './platform/ui';

const LearningCenter = lazy(() => import('./components/learning/LearningCenter'));
const HrWorkspace = lazy(() => import('./components/hr/HrWorkspace'));
const LegalView = lazy(() => import('./components/LegalView'));

const PLATFORM_SECTIONS = new Set([
  'dashboard', 'history', 'resumes', 'coaching', 'performance', 'coding', 'design',
  'voice', 'career', 'assessments', 'organizations', 'plans', 'notifications',
  'settings', 'admin',
]);

export default function App() {
  return (
    <AuthProvider>
      <AppRoot />
    </AuthProvider>
  );
}

function AppRoot() {
  const { user, loading } = useAuth();
  const route = useAppRoute();
  const isLegal = route.section === 'privacy' || route.section === 'terms';
  const isAuthRoute = ['reset-password', 'verify-email'].includes(route.section)
    || route.section === 'auth';
  const isPublicLearning = ['courses', 'questions'].includes(route.section);

  if (loading) {
    return <div className="flex min-h-dvh items-center justify-center bg-[#0b0b18]"><Spinner label="Preparing your workspace…" /></div>;
  }
  if (isLegal) {
    return (
      <Suspense fallback={<div className="p-10 text-white" role="status">Loading legal information…</div>}>
        <LegalView initialTab={route.section} />
      </Suspense>
    );
  }
  if (isAuthRoute || (!user && !isPublicLearning)) return <AuthScreen />;
  if (PLATFORM_SECTIONS.has(route.section)) return <PlatformLayout />;
  return <InterviewApp route={route} />;
}

function InterviewApp({ route }) {
  const [interviews, setInterviews] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [bootstrapping, setBootstrapping] = useState(false);
  const [error, setError] = useState(null);
  const actionPending = useRef(false);
  const isLearning = route.section === 'courses' || route.section === 'questions';
  const isHr = route.section === 'hr';
  const isWorkspace = isLearning || isHr;
  const deepLinkId = route.section === 'interviews' ? Number(route.parts?.[1]) || null : null;

  useEffect(() => {
    if (isLearning) {
      document.title = 'Learning · Laycall';
    } else {
      document.title = isHr ? 'HR Interview Practice · Laycall' : 'Mock Interview · Laycall';
    }
  }, [isLearning, isHr]);

  useEffect(() => {
    if (!deepLinkId) return;
    if (interviews.some((item) => item.id === deepLinkId)) return;
    let cancelled = false;
    (async () => {
      setBootstrapping(true);
      setError(null);
      try {
        const [detail, history, results] = await Promise.all([
          api.getInterview(deepLinkId),
          api.getInterviewQuestions(deepLinkId),
          api.getInterviewResults(deepLinkId).catch(() => null),
        ]);
        if (cancelled) return;
        const messages = [];
        let lastQuestion = null;
        let lastAnswered = null;
        for (const item of history.questions || []) {
          messages.push({ role: 'hr', text: item.question, questionId: item.id });
          if (item.answer) {
            messages.push({ role: 'user', text: item.answer.answer });
            if (item.answer.evaluation) {
              messages.push({ role: 'hr', text: 'Here is your evaluation:', evaluation: item.answer.evaluation });
            }
            lastAnswered = item;
            lastQuestion = item;
          } else {
            lastQuestion = item;
          }
        }
        const answeredCount = (history.questions || []).filter((item) => item.answer).length;
        const hasReport = results?.overall_score != null;
        setInterviews((previous) => [{
          id: detail.id,
          status: detail.status,
          created_at: detail.created_at,
          title: detail.title,
          role: detail.role,
          questionCount: history.questions?.length || 0,
          answeredCount,
          currentQuestion: lastQuestion && !lastQuestion.answer
            ? { question_id: lastQuestion.id, question: lastQuestion.question }
            : lastAnswered
              ? { question_id: lastAnswered.id, question: lastAnswered.question }
              : null,
          questionAnswered: Boolean(lastQuestion?.answer),
          pendingAnswer: null,
          resultsPending: false,
          results: hasReport ? results : null,
          noMoreQuestions: hasReport,
          messages,
        }, ...previous.filter((item) => item.id !== detail.id)]);
        setActiveId(detail.id);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setBootstrapping(false);
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deepLinkId]);

  const activeInterview = interviews.find((iv) => iv.id === activeId);

  function updateInterview(id, update) {
    setInterviews((previous) => previous.map((iv) => iv.id === id ? update(iv) : iv));
  }

  function beginAction() {
    if (actionPending.current) return false;
    actionPending.current = true;
    setLoading(true);
    setError(null);
    return true;
  }

  function finishAction() {
    actionPending.current = false;
    setLoading(false);
  }

  async function handleSetup(file, jobDescription) {
    if (!beginAction()) return;
    try {
      const iv = await api.createInterview(jobDescription);
      const upload = await api.uploadResume(file, iv.id);
      const ready = upload.questions_generated > 0;
      const newInterview = {
        ...iv,
        status: ready ? 'in_progress' : 'pending',
        questionCount: upload.questions_generated,
        answeredCount: 0,
        currentQuestion: null,
        questionAnswered: false,
        pendingAnswer: null,
        resultsPending: false,
        messages: [{
          role: 'hr',
          text: ready
            ? 'Welcome! Your resume has been uploaded and the interview is ready. Click "Next Question" to begin.'
            : 'Your resume was uploaded, but preparing the questions did not finish. Click "Next Question" to try again.',
        }],
      };
      setInterviews((previous) => [newInterview, ...previous]);
      setActiveId(iv.id);
      if (window.location.hash !== '#/interviews') window.location.hash = '#/interviews';
    } catch (err) {
      setError(err.message);
    } finally {
      finishAction();
    }
  }

  async function loadResults(interviewId, expectingComplete) {
    const results = await api.getInterviewResults(interviewId);
    if (results.status === 'completed' && results.overall_score != null) {
      updateInterview(interviewId, (iv) => ({
        ...iv,
        status: 'completed',
        results,
        resultsPending: false,
        messages: iv.results ? iv.messages : [...iv.messages, {
          role: 'hr', text: 'Interview complete! Here are your results:', results,
        }],
      }));
      return;
    }
    updateInterview(interviewId, (iv) => ({ ...iv, resultsPending: expectingComplete }));
    if (expectingComplete) {
      setError('Your final report is not ready yet. Click "Retry Results" to try again.');
    }
  }

  async function handleNext() {
    const iv = activeInterview;
    if (!iv || iv.status === 'completed' || iv.pendingAnswer
      || (iv.currentQuestion && !iv.questionAnswered) || !beginAction()) return;
    try {
      // The adaptive endpoint may insert a targeted follow-up before the next
      // planned question; it is the default path for new and resumed sessions.
      const q = await api.getAdaptiveQuestion(iv.id, iv.currentQuestion?.question_id);
      updateInterview(iv.id, (current) => ({
        ...current,
        status: 'in_progress',
        currentQuestion: q,
        questionAnswered: false,
        messages: [...current.messages, { role: 'hr', text: q.question, questionId: q.question_id }],
      }));
    } catch (err) {
      if (err.status === 404 && err.message === 'No more questions available for this interview') {
        updateInterview(iv.id, (current) => ({ ...current, noMoreQuestions: true, resultsPending: true }));
        try {
          await loadResults(iv.id, true);
        } catch (resultsError) {
          setError(resultsError.message);
        }
      } else {
        setError(err.message);
      }
    } finally {
      finishAction();
    }
  }

  async function evaluateSavedAnswer(iv, answer) {
    const response = await api.evaluateAnswer(iv.id, answer.id);
    const answeredCount = iv.answeredCount + 1;
    updateInterview(iv.id, (current) => ({
      ...current,
      pendingAnswer: null,
      questionAnswered: true,
      answeredCount,
      messages: [...current.messages, {
        role: 'hr', text: 'Here is your evaluation:', evaluation: response.evaluation,
      }],
    }));
    try {
      await loadResults(iv.id, iv.questionCount > 0 && answeredCount >= iv.questionCount);
    } catch (err) {
      updateInterview(iv.id, (current) => ({ ...current, resultsPending: true }));
      setError(err.message);
    }
  }

  async function handleSend(text) {
    const iv = activeInterview;
    if (!iv?.currentQuestion || iv.questionAnswered || iv.pendingAnswer
      || iv.status === 'completed' || !text.trim() || !beginAction()) return false;
    let saved = false;
    try {
      const answer = await api.submitAnswer(iv.id, iv.currentQuestion.question_id, text);
      saved = true;
      updateInterview(iv.id, (current) => ({
        ...current,
        pendingAnswer: answer,
        messages: [...current.messages, { role: 'user', text }],
      }));
      await evaluateSavedAnswer(iv, answer);
    } catch (err) {
      setError(err.message);
    } finally {
      finishAction();
    }
    return saved;
  }

  async function handleRetryEvaluation() {
    const iv = activeInterview;
    if (!iv?.pendingAnswer || !beginAction()) return;
    try {
      await evaluateSavedAnswer(iv, iv.pendingAnswer);
    } catch (err) {
      setError(err.message);
    } finally {
      finishAction();
    }
  }

  async function handleRetryResults() {
    const iv = activeInterview;
    if (!iv || !beginAction()) return;
    try {
      await loadResults(iv.id, true);
    } catch (err) {
      setError(err.message);
    } finally {
      finishAction();
    }
  }

  function handleSelect(id) {
    if (actionPending.current) return;
    setActiveId(id);
    setError(null);
    if (isWorkspace) window.location.hash = '#/interviews';
  }

  if (bootstrapping) {
    return <div className="flex min-h-dvh items-center justify-center bg-[#0b0b18]"><Spinner label="Restoring interview…" /></div>;
  }

  return (
    <div className={isWorkspace ? 'grid lg:grid-cols-[240px_minmax(0,1fr)] h-dvh overflow-hidden bg-[#101022]' : 'grid grid-cols-[260px_1fr_280px] h-screen overflow-hidden'}>
      <div className={isWorkspace ? 'hidden lg:block' : ''}>
        <LeftSidebar
          interviews={interviews}
          activeInterviewId={activeId}
          onSelect={handleSelect}
          onNew={() => handleSelect(null)}
          disabled={loading}
          section={route.section}
        />
      </div>
      {isLearning && (
        <Suspense fallback={<main className="p-10 text-white" role="status">Loading courses…</main>}>
          <LearningCenter route={route} />
        </Suspense>
      )}
      {isHr && (
        <Suspense fallback={<main className="p-10 text-white" role="status">Loading HR practice…</main>}>
          <HrWorkspace key={route.sessionId || 'new'} sessionId={route.sessionId} invalidRoute={Boolean(route.lessonId || route.extra)} />
        </Suspense>
      )}
      <div hidden={isWorkspace} className={isWorkspace ? undefined : 'contents'}>
        <ChatArea
          key={activeId ?? 'setup'}
          interview={activeInterview}
          messages={activeInterview?.messages ?? []}
          onSend={handleSend}
          onNext={handleNext}
          onSetup={handleSetup}
          onRetryEvaluation={handleRetryEvaluation}
          onRetryResults={handleRetryResults}
          loading={loading}
          error={error}
        />
        <RightSidebar interview={activeInterview} />
      </div>
    </div>
  );
}