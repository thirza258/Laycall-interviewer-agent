import * as api from '../api';
import { Card, Empty, Notice, PageHeader, Score, Spinner, formatDate, useAsync } from './ui';

export default function Plans() {
  const state = useAsync(async () => {
    const [plans, subscription, usage] = await Promise.all([
      api.listPlans(), api.getSubscription(), api.getUsage(),
    ]);
    return { plans, subscription, usage };
  }, []);
  if (state.loading) return <Spinner />;
  if (state.error) return <Notice>{state.error}</Notice>;
  const { plans, subscription, usage } = state.data;

  return (
    <div>
      <PageHeader title="Plans & usage" description="Plan limits are enforced on the server. Payment-provider integration is not connected in this deployment." />
      <Notice kind="info">
        Current plan: {subscription.plan.name}. Subscription changes are performed by an administrator until a verified billing webhook is configured.
      </Notice>

      <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {plans.map((plan) => {
          const current = plan.slug === subscription.plan.slug;
          return (
            <Card key={plan.slug} className={current ? 'ring-2 ring-indigo-500' : ''}>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-white">{plan.name}</h2>
                {current && <span className="rounded-full bg-indigo-500/20 px-2 py-0.5 text-[11px] font-semibold text-indigo-200">Current</span>}
              </div>
              <p className="mt-1 min-h-[40px] text-xs text-[#9a96b5]">{plan.description}</p>
              <ul className="mt-3 space-y-1 text-xs text-[#c7c2e0]">
                <li>{plan.quotas.interviews_per_month} interviews / month</li>
                <li>{plan.quotas.voice_minutes_per_month} voice minutes / month</li>
                <li>{plan.quotas.coding_executions_per_month} coding executions / month</li>
                <li>{plan.quotas.storage_mb} MB resume storage</li>
                <li>{plan.features.organization ? 'Organization workspace' : 'Personal account'}</li>
              </ul>
            </Card>
          );
        })}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">This billing period</h2>
          <p className="mb-4 text-xs text-[#8f89ad]">Started {formatDate(usage.period_start)}</p>
          <div className="space-y-4">
            <Score label="Interviews" value={usage.used.interviews} max={Math.max(1, usage.plan.quotas.interviews_per_month)} />
            <Score label="Coding executions" value={usage.used.coding_executions} max={Math.max(1, usage.plan.quotas.coding_executions_per_month)} />
            <Score label="Voice minutes" value={Math.round(usage.used.voice_minutes)} max={Math.max(1, usage.plan.quotas.voice_minutes_per_month)} />
          </div>
        </Card>
        <Card>
          <h2 className="mb-4 text-lg font-semibold text-white">Usage detail</h2>
          {Object.keys(usage.events).length === 0 ? <Empty>No metered usage yet.</Empty> : (
            <ul className="space-y-2">
              {Object.entries(usage.events).map(([kind, value]) => (
                <li key={kind} className="flex justify-between rounded-lg bg-[#181832] px-3 py-2 text-sm">
                  <span className="capitalize text-[#c7c2e0]">{kind.replaceAll('_', ' ')}</span>
                  <span className="text-white">{value.quantity}{value.cost_usd ? ` · $${value.cost_usd.toFixed(4)}` : ''}</span>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-xs text-[#7f7a9c]">Quotas reset at the start of each calendar month. Limits are configurable in the plan catalog.</p>
        </Card>
      </div>
    </div>
  );
}