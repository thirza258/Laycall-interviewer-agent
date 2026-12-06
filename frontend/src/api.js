const API_BASE = '/api/v1';

let accessToken = null;
let refreshPromise = null;

export function setAccessToken(token) {
  accessToken = token || null;
}

export function getAccessToken() {
  return accessToken;
}

// FastAPI answers a 422 with a list of field errors; passing that array
// straight to Error() renders "[object Object]" in the UI.
export function errorMessage(payload, res) {
  const detail = payload?.error?.message || payload?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item.msg || String(item)).join('; ');
  }
  return `Request failed: ${res.status}`;
}

async function readError(res) {
  const payload = await res.json().catch(() => null);
  const error = new Error(errorMessage(payload, res));
  error.status = res.status;
  error.code = payload?.error?.code;
  error.requestId = payload?.error?.request_id;
  return error;
}

async function rawRequest(url, options = {}) {
  return fetch(`${API_BASE}${url}`, {
    credentials: 'include',
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  });
}

async function request(url, options = {}, { retry = true } = {}) {
  const headers = { ...options.headers };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (options.body instanceof FormData) delete headers['Content-Type'];
  const res = await rawRequest(url, { ...options, headers });
  if (res.status === 401 && retry && !url.startsWith('/auth/')) {
    try {
      await refreshSession();
      return await request(url, options, { retry: false });
    } catch {
      window.dispatchEvent(new Event('laycall:unauthorized'));
    }
  }
  if (!res.ok) throw await readError(res);
  if (res.status === 204) return null;
  return res.json();
}

export async function refreshSession() {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    const res = await rawRequest('/auth/refresh', { method: 'POST', body: '{}' });
    if (!res.ok) throw await readError(res);
    const data = await res.json();
    setAccessToken(data.access_token);
    return data;
  })();
  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

export async function login(email, password) {
  const data = await request('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  }, { retry: false });
  setAccessToken(data.access_token);
  return data;
}

export async function register(email, password, displayName) {
  const data = await request('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password, display_name: displayName }),
  }, { retry: false });
  setAccessToken(data.access_token);
  return data;
}

export async function logout() {
  try {
    await request('/auth/logout', { method: 'POST', body: '{}' }, { retry: false });
  } finally {
    setAccessToken(null);
  }
}

export async function getAuthConfig() {
  const res = await fetch(`${API_BASE}/auth/config`);
  return res.ok ? res.json() : { google_oauth_enabled: false };
}

export function getGoogleAuthUrl() {
  return request('/auth/oauth/google/start');
}

export function exchangeOAuthCode(code) {
  return request('/auth/oauth/exchange', {
    method: 'POST', body: JSON.stringify({ code }),
  }, { retry: false }).then((data) => {
    setAccessToken(data.access_token);
    return data;
  });
}

export function requestPasswordReset(email) {
  return request('/auth/password-reset/request', {
    method: 'POST', body: JSON.stringify({ email }),
  }, { retry: false });
}

export function confirmPasswordReset(token, newPassword) {
  return request('/auth/password-reset/confirm', {
    method: 'POST', body: JSON.stringify({ token, new_password: newPassword }),
  }, { retry: false });
}

export function resendVerification() {
  return request('/auth/resend-verification', { method: 'POST' }, { retry: false });
}

export function verifyEmail(token) {
  return request('/auth/verify-email', {
    method: 'POST', body: JSON.stringify({ token }),
  }, { retry: false });
}

export function getMe() {
  return request('/users/me');
}

export function updateProfile(payload) {
  return request('/users/me', { method: 'PATCH', body: JSON.stringify(payload) });
}

export function changePassword(currentPassword, newPassword) {
  return request('/users/me/password', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}

export function listSessions() {
  return request('/users/me/sessions');
}

export function revokeSession(sessionId) {
  return request(`/users/me/sessions/${sessionId}`, { method: 'DELETE' });
}

export function deleteAccount(password) {
  return request('/users/me', { method: 'DELETE', body: JSON.stringify({ password }) });
}

export function exportData() {
  return request('/users/me/export');
}

// ---------------------------------------------------------------------
// Interviews
// ---------------------------------------------------------------------
export async function uploadResume(file, interviewId) {
  const form = new FormData();
  form.append('file', file);
  if (interviewId) form.append('interview_id', interviewId);
  const headers = accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
  const res = await fetch(`${API_BASE}/resumes`, {
    method: 'POST', body: form, credentials: 'include', headers,
  });
  if (!res.ok) throw await readError(res);
  return res.json();
}

export function createInterview(jobDescription, resumeId = null, config = {}) {
  const body = { job_description: jobDescription, ...config };
  if (resumeId) body.resume_id = resumeId;
  return request('/interviews', { method: 'POST', body: JSON.stringify(body) });
}

export function listInterviews(params = {}) {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== '')
  ).toString();
  return request(`/interviews${query ? `?${query}` : ''}`);
}

export function getDashboard() {
  return request('/interviews/dashboard');
}

export function getInterview(interviewId) {
  return request(`/interviews/${interviewId}`);
}

export function deleteInterview(interviewId) {
  return request(`/interviews/${interviewId}`, { method: 'DELETE' });
}

export function getNextQuestion(interviewId, lastQuestionId) {
  const params = lastQuestionId ? `?last_question_id=${lastQuestionId}` : '';
  return request(`/interviews/${interviewId}/question${params}`);
}

export function getAdaptiveQuestion(interviewId, lastQuestionId) {
  return request(`/interviews/${interviewId}/next-question`, {
    method: 'POST',
    body: JSON.stringify({ last_question_id: lastQuestionId ?? null }),
  });
}

export function getCoverage(interviewId) {
  return request(`/interviews/${interviewId}/coverage`);
}

export function submitAnswer(interviewId, questionId, answer, source = 'text') {
  return request(`/interviews/${interviewId}/answers`, {
    method: 'POST',
    body: JSON.stringify({ question_id: questionId, answer, source }),
  });
}

export function evaluateAnswer(interviewId, answerId) {
  return request(`/interviews/${interviewId}/answers/${answerId}/evaluate`, { method: 'POST' });
}

export function evaluateCompetency(interviewId, answerId, competency) {
  return request(`/interviews/${interviewId}/answers/${answerId}/competency-evaluate`, {
    method: 'POST', body: JSON.stringify({ competency }),
  });
}

export function getInterviewQuestions(interviewId) {
  return request(`/interviews/${interviewId}/questions`);
}

export function getInterviewResults(interviewId) {
  return request(`/interviews/${interviewId}/results`);
}

export function getEvaluations(interviewId) {
  return request(`/interviews/${interviewId}/evaluations`);
}

export function endInterview(interviewId) {
  return request(`/interviews/${interviewId}/end`, { method: 'POST' });
}

// ---------------------------------------------------------------------
// Resumes
// ---------------------------------------------------------------------
export function listResumes(params = {}) {
  const query = new URLSearchParams(params).toString();
  return request(`/resumes${query ? `?${query}` : ''}`);
}

export function downloadResume(resumeId) {
  return request(`/resumes/${resumeId}/download`);
}

export function deleteResume(resumeId) {
  return request(`/resumes/${resumeId}`, { method: 'DELETE' });
}

export function associateResume(resumeId, interviewId) {
  return request(`/resumes/${resumeId}?interview_id=${interviewId}`, { method: 'PATCH' });
}

// ---------------------------------------------------------------------
// Coaching / performance / notifications / plans
// ---------------------------------------------------------------------
export function createCoachingPlan(payload) {
  return request('/coaching/plans', { method: 'POST', body: JSON.stringify(payload) });
}

export function listCoachingPlans() {
  return request('/coaching/plans');
}

export function updateCoachingItem(planId, itemId, status) {
  return request(`/coaching/plans/${planId}/items/${itemId}`, {
    method: 'PATCH', body: JSON.stringify({ status }),
  });
}

export function recordCoachingProgress(payload) {
  return request('/coaching/progress', { method: 'POST', body: JSON.stringify(payload) });
}

export function getCoachingProgress() {
  return request('/coaching/progress');
}

export function getPerformance() {
  return request('/users/me/performance');
}

export function listNotifications(params = {}) {
  const query = new URLSearchParams(params).toString();
  return request(`/users/me/notifications${query ? `?${query}` : ''}`);
}

export function markNotificationRead(id) {
  return request(`/users/me/notifications/${id}/read`, { method: 'POST' });
}

export function markAllNotificationsRead() {
  return request('/users/me/notifications/read-all', { method: 'POST' });
}

export function updateNotificationPreferences(preferences) {
  return request('/users/me/notification-preferences', {
    method: 'PATCH', body: JSON.stringify(preferences),
  });
}

export function registerDeviceToken(token, platform = 'web') {
  return request('/users/me/device-tokens', {
    method: 'POST', body: JSON.stringify({ token, platform }),
  });
}

export function listPlans() {
  return fetch(`${API_BASE}/plans`).then(async (res) => {
    if (!res.ok) throw await readError(res);
    return res.json();
  });
}

export function getSubscription() {
  return request('/subscriptions/me');
}

export function getUsage() {
  return request('/usage');
}

// ---------------------------------------------------------------------
// Coding
// ---------------------------------------------------------------------
export function createCodingSession(payload) {
  return request('/coding/sessions', { method: 'POST', body: JSON.stringify(payload) });
}

export function listCodingSessions() {
  return request('/coding/sessions');
}

export function getCodingSession(sessionId) {
  return request(`/coding/sessions/${sessionId}`);
}

export function saveCodingCode(sessionId, code) {
  return request(`/coding/sessions/${sessionId}`, {
    method: 'PATCH', body: JSON.stringify({ code }),
  });
}

export function executeCodingCode(sessionId, code, customInput = null) {
  return request(`/coding/sessions/${sessionId}/execute`, {
    method: 'POST', body: JSON.stringify({ code, custom_input: customInput }),
  });
}

export function submitCodingSolution(sessionId, code, explanation = null) {
  return request(`/coding/sessions/${sessionId}/submit`, {
    method: 'POST', body: JSON.stringify({ code, explanation }),
  });
}

// ---------------------------------------------------------------------
// System design
// ---------------------------------------------------------------------
export function createDesignSession(payload) {
  return request('/system-design/sessions', { method: 'POST', body: JSON.stringify(payload) });
}

export function listDesignSessions() {
  return request('/system-design/sessions');
}

export function getDesignSession(sessionId) {
  return request(`/system-design/sessions/${sessionId}`);
}

export function updateDesignSession(sessionId, payload) {
  return request(`/system-design/sessions/${sessionId}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  });
}

export function analyzeDesignSession(sessionId) {
  return request(`/system-design/sessions/${sessionId}/analyze`, { method: 'POST' });
}

export function nextDesignQuestion(sessionId) {
  return request(`/system-design/sessions/${sessionId}/next-question`, { method: 'POST' });
}

// ---------------------------------------------------------------------
// Voice
// ---------------------------------------------------------------------
export function createVoiceSession(payload = {}) {
  return request('/voice/sessions', { method: 'POST', body: JSON.stringify(payload) });
}

export function appendVoiceTranscript(sessionId, segment) {
  return request(`/voice/sessions/${sessionId}/transcript`, {
    method: 'POST', body: JSON.stringify(segment),
  });
}

export function analyzeVoiceSession(sessionId) {
  return request(`/voice/sessions/${sessionId}/analyze`, { method: 'POST' });
}

export function setVoiceConsent(sessionId, consent) {
  return request(`/voice/sessions/${sessionId}`, {
    method: 'PATCH', body: JSON.stringify({ audio_consent: consent }),
  });
}

// ---------------------------------------------------------------------
// Career / assessments
// ---------------------------------------------------------------------
export function createRoadmap(payload) {
  return request('/career/roadmaps', { method: 'POST', body: JSON.stringify(payload) });
}

export function listRoadmaps() {
  return request('/career/roadmaps');
}

export function updateRoadmapMilestone(roadmapId, milestoneId, payload) {
  return request(`/career/roadmaps/${roadmapId}/milestones/${milestoneId}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  });
}

export function createAssessment(payload) {
  return request('/assessments', { method: 'POST', body: JSON.stringify(payload) });
}

export function listAssessments() {
  return request('/assessments');
}

export function submitAssessment(assessmentId, answers) {
  return request(`/assessments/${assessmentId}/submit`, {
    method: 'POST', body: JSON.stringify({ answers }),
  });
}

export function getAssessmentResults(assessmentId) {
  return request(`/assessments/${assessmentId}/results`);
}

// ---------------------------------------------------------------------
// Organizations
// ---------------------------------------------------------------------
export function createOrganization(name, slug = null) {
  return request('/organizations', {
    method: 'POST', body: JSON.stringify({ name, slug }),
  });
}

export function listOrganizations() {
  return request('/organizations');
}

export function getOrganization(orgId) {
  return request(`/organizations/${orgId}`);
}

export function listOrganizationMembers(orgId) {
  return request(`/organizations/${orgId}/members`);
}

export function inviteOrganizationMember(orgId, email, role) {
  return request(`/organizations/${orgId}/invitations`, {
    method: 'POST', body: JSON.stringify({ email, role }),
  });
}

export function joinOrganization(token) {
  return request('/organizations/join', { method: 'POST', body: JSON.stringify({ token }) }, { retry: false });
}

export function listHrTemplates(orgId) {
  return request(`/organizations/${orgId}/hr/templates`);
}

export function createHrTemplate(orgId, payload) {
  return request(`/organizations/${orgId}/hr/templates`, {
    method: 'POST', body: JSON.stringify(payload),
  });
}

export function listHrQuestions(orgId) {
  return request(`/organizations/${orgId}/hr/questions`);
}

export function createHrQuestion(orgId, payload) {
  return request(`/organizations/${orgId}/hr/questions`, {
    method: 'POST', body: JSON.stringify(payload),
  });
}

export function getOrganizationAnalytics(orgId) {
  return request(`/organizations/${orgId}/analytics`);
}

// ---------------------------------------------------------------------
// AI settings / admin
// ---------------------------------------------------------------------
export function getAiModels() {
  return request('/ai/models');
}

export function getAiSettings() {
  return request('/ai/settings');
}

export function updateAiPreferences(payload) {
  return request('/ai/preferences', { method: 'PATCH', body: JSON.stringify(payload) });
}

export function getAdminAiOperations(days = 7) {
  return request(`/admin/ai/operations?days=${days}`);
}

export function listPrompts() {
  return request('/admin/prompts');
}

export function createPromptVersion(promptId, payload) {
  return request(`/admin/prompts/${promptId}/versions`, {
    method: 'POST', body: JSON.stringify(payload),
  });
}

// ---------------------------------------------------------------------
// Jobs / health / HR (existing)
// ---------------------------------------------------------------------
export function getJob(jobId) {
  return request(`/jobs/${jobId}`);
}

export function healthCheck() {
  return fetch('/health').then(async (res) => {
    if (!res.ok) throw await readError(res);
    return res.json();
  });
}

export function createHrInterview(id, profile, scenarioType = 'technical_screening') {
  return request('/hr-interviews', {
    method: 'POST', body: JSON.stringify({ id, profile, scenario_type: scenarioType }),
  });
}

export function generateHrPersona(payload) {
  return request('/hr-interviews/personas/generate', {
    method: 'POST', body: JSON.stringify(payload),
  });
}

export function getHrInterview(id, signal) {
  return request(`/hr-interviews/${encodeURIComponent(id)}`, { signal });
}

export function askHrCandidate(id, question, requestId, expectedTurnCount) {
  return request(`/hr-interviews/${encodeURIComponent(id)}/questions`, {
    method: 'POST',
    body: JSON.stringify({ question, request_id: requestId, expected_turn_count: expectedTurnCount }),
  });
}

export function finishHrInterview(id) {
  return request(`/hr-interviews/${encodeURIComponent(id)}/finish`, { method: 'POST' });
}