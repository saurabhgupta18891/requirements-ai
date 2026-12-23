import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { describeError, getUsage, openBillingPortal, startCheckout, type Usage } from '../utils/api'

const PLAN_LABEL = { individual: 'Individual', team: 'Team' } as const
const SUCCESS_POLL_MS = 2000
const SUCCESS_POLL_MAX = 10

/** Go to Stripe: the browser leaves the app, so the new URL replaces the page. */
const goTo = (url: string) => window.location.assign(url)

/** Upgrade buttons; each one opens a Stripe Checkout session. */
export function UpgradeActions() {
  const checkout = useMutation({ mutationFn: startCheckout, onSuccess: ({ url }) => goTo(url) })
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" disabled={checkout.isPending} onClick={() => checkout.mutate('individual')}
        className="text-xs font-medium px-3 py-1.5 rounded-md bg-cobalt text-white hover:bg-cobalt-hover disabled:opacity-50 transition-colors">
        Upgrade — Individual $29/mo
      </button>
      <button type="button" disabled={checkout.isPending} onClick={() => checkout.mutate('team')}
        className="text-xs font-medium px-3 py-1.5 rounded-md border border-cobalt text-cobalt hover:bg-cobalt-light disabled:opacity-50 transition-colors">
        Team $99/mo
      </button>
      {checkout.isError && <span role="alert" className="text-xs text-rejected">{describeError(checkout.error)}</span>}
    </div>
  )
}

function ManageBilling() {
  const portal = useMutation({ mutationFn: openBillingPortal, onSuccess: ({ url }) => goTo(url) })
  return (
    <span className="flex items-center gap-2">
      <button type="button" disabled={portal.isPending} onClick={() => portal.mutate()}
        className="text-xs px-3 py-1.5 rounded-md border border-border text-ink hover:bg-surface disabled:opacity-50 transition-colors">
        Manage billing
      </button>
      {portal.isError && <span role="alert" className="text-xs text-rejected">{describeError(portal.error)}</span>}
    </span>
  )
}

/** After paying, Stripe sends the user back with ?billing=success; the plan changes when the webhook lands. */
function useSuccessPolling(usage: Usage | undefined, refetch: () => unknown) {
  const returning = new URLSearchParams(window.location.search).get('billing') === 'success'
  const [tries, setTries] = useState(0)
  const waiting = returning && usage?.plan === 'free' && tries < SUCCESS_POLL_MAX

  useEffect(() => {
    if (!waiting) return
    const timer = setTimeout(() => {
      setTries(n => n + 1)
      refetch()
    }, SUCCESS_POLL_MS)
    return () => clearTimeout(timer)
  }, [waiting, tries, refetch])

  return { returning, waiting }
}

/** Plan and monthly run usage, with the upgrade / manage-billing actions. Hidden in local mode. */
export default function UsageBanner() {
  const { data: usage, refetch } = useQuery({ queryKey: ['usage'], queryFn: getUsage, retry: false })
  const { returning, waiting } = useSuccessPolling(usage, refetch)

  if (!usage || usage.plan === 'local') return null

  if (usage.plan !== 'free') {
    return (
      <div role="status" data-testid="usage-banner"
        className="flex items-center justify-between gap-4 bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm rounded-md px-4 py-2.5 mb-6">
        <span>
          <span className="font-medium">{PLAN_LABEL[usage.plan]} plan</span> — unlimited runs
          <span className="text-xs ml-2">({usage.used} this month)</span>
        </span>
        <ManageBilling />
      </div>
    )
  }

  const limit = usage.limit ?? 0
  const exhausted = usage.used >= limit
  return (
    <div role="status" data-testid="usage-banner"
      className={`flex flex-wrap items-center justify-between gap-3 text-sm rounded-md px-4 py-2.5 mb-6 border ${
        exhausted ? 'bg-red-50 border-red-200 text-red-800' : 'bg-white border-border text-ink'
      }`}>
      <span>
        {returning && waiting ? (
          'Thanks! Activating your plan…'
        ) : exhausted ? (
          <><span className="font-medium">You've used all {limit} free runs this month.</span> Upgrade to keep generating.</>
        ) : (
          <><span className="font-medium">{usage.used} of {limit}</span> free runs used this month</>
        )}
      </span>
      <UpgradeActions />
    </div>
  )
}
