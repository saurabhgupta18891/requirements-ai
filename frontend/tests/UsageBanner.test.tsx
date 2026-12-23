import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import UsageBanner from '../src/components/UsageBanner'
import NewRun from '../src/pages/NewRun'
import type { Usage } from '../src/utils/api'

const usage = (over: Partial<Usage> = {}): Usage => ({
  plan: 'free', used: 2, limit: 3, remaining: 1, period_start: '2026-12-01T00:00:00+00:00', period_end: '2027-01-01T00:00:00+00:00', ...over,
})

type Reply = { status?: number; body: unknown }
let routes: Record<string, Reply | (() => Reply)>
let fetchFn: ReturnType<typeof vi.fn>
let assign: ReturnType<typeof vi.fn>

function reply(url: string, method: string): Reply {
  const key = `${method} ${new URL(url).pathname}`
  const found = routes[key]
  if (!found) return { status: 404, body: { detail: `no mock for ${key}` } }
  return typeof found === 'function' ? found() : found
}

beforeEach(() => {
  routes = {}
  fetchFn = vi.fn((url: string, init?: RequestInit) => {
    const { status = 200, body } = reply(url, init?.method ?? 'GET')
    return Promise.resolve({
      ok: status < 400, status,
      json: () => Promise.resolve(body),
      text: () => Promise.resolve(JSON.stringify(body)),
    })
  })
  vi.stubGlobal('fetch', fetchFn)
  assign = vi.fn()
  vi.stubGlobal('location', { ...window.location, assign, search: '' })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const mount = (ui: React.ReactElement) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
    <MemoryRouter>{ui}</MemoryRouter>
  </QueryClientProvider>
)

const banner = () => screen.findByTestId('usage-banner')

describe('UsageBanner', () => {
  it('shows nothing in local mode (auth off)', async () => {
    routes['GET /billing/usage'] = { body: usage({ plan: 'local', limit: null, remaining: null }) }
    mount(<UsageBanner />)
    await waitFor(() => expect(fetchFn).toHaveBeenCalled())
    expect(screen.queryByTestId('usage-banner')).not.toBeInTheDocument()
  })

  it('shows nothing when the usage cannot be loaded', async () => {
    routes['GET /billing/usage'] = { status: 500, body: { detail: 'boom' } }
    mount(<UsageBanner />)
    await waitFor(() => expect(fetchFn).toHaveBeenCalled())
    expect(screen.queryByTestId('usage-banner')).not.toBeInTheDocument()
  })

  it('shows "2 of 3 free runs used this month" with the upgrade options', async () => {
    routes['GET /billing/usage'] = { body: usage() }
    mount(<UsageBanner />)
    expect(await banner()).toHaveTextContent('2 of 3 free runs used this month')
    expect(screen.getByRole('button', { name: /Individual \$29/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Team \$99/ })).toBeInTheDocument()
  })

  it('shows a fresh month as 0 of 3', async () => {
    routes['GET /billing/usage'] = { body: usage({ used: 0, remaining: 3 }) }
    mount(<UsageBanner />)
    expect(await banner()).toHaveTextContent('0 of 3 free runs used this month')
  })

  it('says the free runs are used up, in red, once the limit is reached', async () => {
    routes['GET /billing/usage'] = { body: usage({ used: 3, remaining: 0 }) }
    mount(<UsageBanner />)
    const el = await banner()
    expect(el).toHaveTextContent("You've used all 3 free runs this month")
    expect(el.className).toContain('bg-red-50')
    expect(screen.getByRole('button', { name: /Individual \$29/ })).toBeInTheDocument()
  })

  it.each([
    [/Individual \$29/, 'individual'],
    [/Team \$99/, 'team'],
  ])('upgrading (%s) opens Stripe Checkout for the chosen plan', async (label, plan) => {
    routes['GET /billing/usage'] = { body: usage() }
    routes['POST /billing/checkout'] = { body: { url: 'https://checkout.stripe.test/s' } }
    mount(<UsageBanner />)
    await banner()
    await userEvent.click(screen.getByRole('button', { name: label }))
    await waitFor(() => expect(assign).toHaveBeenCalledWith('https://checkout.stripe.test/s'))
    const call = fetchFn.mock.calls.find(([u]) => String(u).endsWith('/billing/checkout'))!
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ plan })
  })

  it('shows why an upgrade failed and stays on the page', async () => {
    routes['GET /billing/usage'] = { body: usage() }
    routes['POST /billing/checkout'] = { status: 503, body: { detail: 'Billing is not configured' } }
    mount(<UsageBanner />)
    await banner()
    await userEvent.click(screen.getByRole('button', { name: /Individual/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Billing is not configured')
    expect(assign).not.toHaveBeenCalled()
  })

  it.each([['individual', 'Individual'], ['team', 'Team']] as const)(
    'a %s subscriber sees an unlimited-runs banner and Manage billing, not upgrade buttons',
    async (plan, label) => {
      routes['GET /billing/usage'] = { body: usage({ plan, used: 41, limit: null, remaining: null }) }
      routes['POST /billing/portal'] = { body: { url: 'https://portal.stripe.test/p' } }
      mount(<UsageBanner />)
      const el = await banner()
      expect(el).toHaveTextContent(`${label} plan — unlimited runs`)
      expect(el).toHaveTextContent('41 this month')
      expect(screen.queryByRole('button', { name: /Upgrade|Individual \$29|Team \$99/ })).not.toBeInTheDocument()
      await userEvent.click(screen.getByRole('button', { name: 'Manage billing' }))
      await waitFor(() => expect(assign).toHaveBeenCalledWith('https://portal.stripe.test/p'))
    }
  )

  it('after returning from Stripe it keeps checking until the webhook has upgraded the plan', async () => {
    vi.stubGlobal('location', { ...window.location, assign, search: '?billing=success' })
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let calls = 0
    routes['GET /billing/usage'] = () => ({ body: ++calls < 3 ? usage({ used: 1 }) : usage({ plan: 'individual', limit: null, remaining: null }) })
    mount(<UsageBanner />)
    expect(await banner()).toHaveTextContent('Activating your plan')
    await vi.advanceTimersByTimeAsync(2100)
    expect(await banner()).toHaveTextContent('Activating your plan')
    await vi.advanceTimersByTimeAsync(2100)
    await waitFor(() => expect(screen.getByTestId('usage-banner')).toHaveTextContent('Individual plan — unlimited runs'))
  })

  it('stops waiting after a while if the plan never changes', async () => {
    vi.stubGlobal('location', { ...window.location, assign, search: '?billing=success' })
    vi.useFakeTimers({ shouldAdvanceTime: true })
    routes['GET /billing/usage'] = { body: usage({ used: 1 }) }
    mount(<UsageBanner />)
    await banner()
    await vi.advanceTimersByTimeAsync(2100 * 11)
    await waitFor(() => expect(screen.getByTestId('usage-banner')).toHaveTextContent('1 of 3 free runs used this month'))
    const polls = fetchFn.mock.calls.length
    await vi.advanceTimersByTimeAsync(10_000)
    expect(fetchFn.mock.calls.length).toBe(polls)
  })
})

describe('starting a run when the free runs are used up', () => {
  async function submit() {
    routes['GET /config'] = { body: { default_model: 'm', allowed_models: [], ia_enabled: false } }
    routes['GET /billing/usage'] = { body: usage({ used: 3, remaining: 0 }) }
    routes['POST /start'] = {
      status: 402,
      body: { detail: { code: 'free_limit_reached', message: 'You have used all 3 free runs this month. Upgrade to keep generating.', usage: usage({ used: 3 }) } },
    }
    mount(<NewRun />)
    await userEvent.type(screen.getByLabelText(/Product name/i), 'Acme')
    await userEvent.type(screen.getByLabelText(/Feature requests/i), 'Login')
    await userEvent.click(screen.getByRole('button', { name: /Generate requirements/i }))
  }

  it('explains the limit in words and offers the upgrade right there', async () => {
    await submit()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('You have used all 3 free runs this month. Upgrade to keep generating.')
    expect(alert).not.toHaveTextContent('{')                       // not a raw JSON dump
    expect(alert).toHaveTextContent('Individual $29/mo')
  })
})
