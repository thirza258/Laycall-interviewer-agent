import { useState } from 'react';
import * as api from '../api';
import useAppRoute from '../hooks/useAppRoute';
import { Card, Empty, Notice, PageHeader, Spinner, buttonClass, inputClass, useAsync } from './ui';

export default function Organizations() {
  const route = useAppRoute();
  const joining = route.section === 'organizations' && route.parts?.[1] === 'join';
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState({ name: '', slug: '' });
  const [invite, setInvite] = useState({ email: '', role: 'member' });
  const [template, setTemplate] = useState({ name: '', role: 'Backend Engineer', competencies: 'API design, Databases' });
  const [question, setQuestion] = useState({ question: '', competency: '', question_type: 'behavioral' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);
  const orgs = useAsync(() => api.listOrganizations(), []);
  const detail = useAsync(async () => {
    if (!selected) return null;
    const [organization, members, templates, questions, analytics] = await Promise.all([
      api.getOrganization(selected),
      api.listOrganizationMembers(selected),
      api.listHrTemplates(selected),
      api.listHrQuestions(selected),
      api.getOrganizationAnalytics(selected).catch(() => null),
    ]);
    return { organization, members, templates, questions, analytics };
  }, [selected]);

  async function join() {
    setBusy(true);
    setError(null);
    try {
      await api.joinOrganization(route.params.token);
      setMessage('You joined the organization.');
      orgs.reload();
      window.location.hash = '#/organizations';
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function createOrg(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const org = await api.createOrganization(form.name, form.slug || null);
      setForm({ name: '', slug: '' });
      orgs.reload();
      setSelected(org.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function sendInvite(event) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.inviteOrganizationMember(selected, invite.email, invite.role);
      setInvite({ email: '', role: 'member' });
      setMessage('Invitation sent. The recipient must sign in with that email to accept.');
      detail.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function createTemplate(event) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.createHrTemplate(selected, {
        name: template.name,
        role: template.role,
        competencies: template.competencies.split(',').map((item) => item.trim()).filter(Boolean),
        stages: [],
      });
      setTemplate({ ...template, name: '' });
      detail.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function createQuestion(event) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.createHrQuestion(selected, question);
      setQuestion({ question: '', competency: '', question_type: 'behavioral' });
      detail.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (joining) {
    return (
      <div>
        <PageHeader title="Join an organization" description="Accept the invitation sent to your account email." />
        {error && <Notice>{error}</Notice>}
        {message && <Notice kind="success">{message}</Notice>}
        <Card>
          <button className={buttonClass} onClick={join} disabled={busy || !route.params.token}>{busy ? 'Joining…' : 'Accept invitation'}</button>
        </Card>
      </div>
    );
  }

  return (
    <div>
      <PageHeader title="Organizations" description="Shared HR workspaces with role-based access and tenant isolation." />
      {error && <div className="mb-4"><Notice>{error}</Notice></div>}
      {message && <div className="mb-4"><Notice kind="success">{message}</Notice></div>}

      <div className="grid gap-6 xl:grid-cols-[300px_1fr]">
        <div className="space-y-4">
          <Card>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Create organization</h2>
            <form className="space-y-2" onSubmit={createOrg}>
              <input className={inputClass} required placeholder="Organization name" value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })} />
              <input className={inputClass} placeholder="Slug (optional)" value={form.slug}
                onChange={(event) => setForm({ ...form, slug: event.target.value })} />
              <button className={`${buttonClass} w-full`} type="submit" disabled={busy}>Create</button>
            </form>
          </Card>
          <Card>
            <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-[#9a96b5]">Your organizations</h2>
            {orgs.loading ? <Spinner /> : orgs.data?.length ? (
              <ul className="space-y-1">
                {orgs.data.map((org) => (
                  <li key={org.id}>
                    <button className={`w-full rounded-lg px-2 py-2 text-left ${selected === org.id ? 'bg-[#24244a]' : 'hover:bg-[#20203f]'}`} onClick={() => setSelected(org.id)}>
                      <span className="block text-sm font-medium text-white">{org.name}</span>
                      <span className="text-[11px] text-[#7f7a9c]">{org.role} · {org.member_count} member(s)</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-[#8f89ad]">No organizations yet.</p>}
          </Card>
        </div>

        <div>
          {!selected ? <Empty>Select or create an organization to manage its workspace.</Empty> : detail.loading ? <Spinner /> : detail.error ? <Notice>{detail.error}</Notice> : detail.data && (
            <div className="space-y-5">
              <Card>
                <h2 className="text-lg font-semibold text-white">{detail.data.organization.name}</h2>
                <p className="text-xs text-[#8f89ad]">/{detail.data.organization.slug} · your role: {detail.data.organization.role}</p>
                {detail.data.analytics && (
                  <div className="mt-4 grid gap-3 sm:grid-cols-4">
                    {[
                      ['Members', detail.data.analytics.members],
                      ['Practice sessions', detail.data.analytics.hr_practice_sessions],
                      ['Completed', detail.data.analytics.completed_practice_sessions],
                      ['Evaluations', detail.data.analytics.interviewer_evaluations],
                    ].map(([label, value]) => (
                      <div key={label} className="rounded-lg bg-[#181832] p-3"><p className="text-[11px] uppercase text-[#8f89ad]">{label}</p><p className="text-xl font-bold text-white">{value}</p></div>
                    ))}
                  </div>
                )}
                {detail.data.analytics?.privacy_note && <p className="mt-3 text-xs text-[#7f7a9c]">{detail.data.analytics.privacy_note}</p>}
              </Card>

              <Card>
                <h2 className="mb-3 text-lg font-semibold text-white">Members</h2>
                <ul className="divide-y divide-[#24244a]">
                  {detail.data.members.map((member) => (
                    <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                      <span className="text-white">{member.display_name} <span className="text-xs text-[#7f7a9c]">{member.email}</span></span>
                      <span className="text-xs uppercase text-indigo-200">{member.role}</span>
                    </li>
                  ))}
                </ul>
                <form className="mt-4 grid gap-2 md:grid-cols-[1fr_160px_auto]" onSubmit={sendInvite}>
                  <input className={inputClass} type="email" required placeholder="Email" value={invite.email}
                    onChange={(event) => setInvite({ ...invite, email: event.target.value })} />
                  <select className={inputClass} value={invite.role} onChange={(event) => setInvite({ ...invite, role: event.target.value })}>
                    {['member', 'interviewer', 'hr_manager', 'admin'].map((role) => <option key={role} value={role}>{role}</option>)}
                  </select>
                  <button className={buttonClass} type="submit" disabled={busy}>Invite</button>
                </form>
              </Card>

              <Card>
                <h2 className="mb-3 text-lg font-semibold text-white">Interview templates</h2>
                {detail.data.templates.length ? (
                  <ul className="space-y-2">
                    {detail.data.templates.map((item) => (
                      <li key={item.id} className="rounded-lg bg-[#181832] p-3 text-sm">
                        <p className="font-medium text-white">{item.name}</p>
                        <p className="text-xs text-[#8f89ad]">{item.role || 'Any role'} · {item.competencies.join(', ') || 'no competencies'}</p>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-[#8f89ad]">No templates yet.</p>}
                <form className="mt-3 grid gap-2 md:grid-cols-[1fr_1fr_1fr_auto]" onSubmit={createTemplate}>
                  <input className={inputClass} required placeholder="Template name" value={template.name}
                    onChange={(event) => setTemplate({ ...template, name: event.target.value })} />
                  <input className={inputClass} placeholder="Role" value={template.role}
                    onChange={(event) => setTemplate({ ...template, role: event.target.value })} />
                  <input className={inputClass} placeholder="Competencies (comma separated)" value={template.competencies}
                    onChange={(event) => setTemplate({ ...template, competencies: event.target.value })} />
                  <button className={buttonClass} type="submit" disabled={busy}>Add</button>
                </form>
              </Card>

              <Card>
                <h2 className="mb-3 text-lg font-semibold text-white">Question library</h2>
                {detail.data.questions.length ? (
                  <ul className="space-y-2">
                    {detail.data.questions.map((item) => (
                      <li key={item.id} className="rounded-lg bg-[#181832] p-3 text-sm text-[#c7c2e0]">
                        {item.question} <span className="text-xs text-[#7f7a9c]">({item.competency || 'general'})</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-[#8f89ad]">No questions yet.</p>}
                <form className="mt-3 grid gap-2 md:grid-cols-[1fr_1fr_auto]" onSubmit={createQuestion}>
                  <input className={inputClass} required placeholder="Question" value={question.question}
                    onChange={(event) => setQuestion({ ...question, question: event.target.value })} />
                  <input className={inputClass} placeholder="Competency" value={question.competency}
                    onChange={(event) => setQuestion({ ...question, competency: event.target.value })} />
                  <button className={buttonClass} type="submit" disabled={busy}>Add</button>
                </form>
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}