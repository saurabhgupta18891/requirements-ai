import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// The Clerk components are replaced by stand-ins whose state the tests control.
const clerk = { signedIn: false, token: 'tok-123' as string | null }
vi.mock('@clerk/clerk-react', () => ({
  SignIn: () => <div data-testid="clerk-sign-in" />,
  SignedIn: ({ children }: { children: React.ReactNode }) => (clerk.signedIn ? <>{children}</> : null),
  SignedOut: ({ children }: { children: React.ReactNode }) => (clerk.signedIn ? null : <>{children}</>),
  UserButton: () => <div data-testid="clerk-user-button" />,
  useAuth: () => ({ getToken: () => Promise.resolve(clerk.token) }),
}))

const flags = { enabled: true }
vi.mock('../src/utils/auth', async importOriginal => {
  const real = await importOriginal<typeof import('../src/utils/auth')>()
  return { ...real, get authEnabled() { return flags.enabled } }
})

import AuthGate from '../src/components/AuthGate'
import UserMenu from '../src/components/UserMenu'
import { getRun, startCheckout, exportRun, ApiError, describeError, isLimitReached } from '../src/utils/api'
import { getAuthToken, setTokenGetter } from '../src/utils/auth'

const ok = (body: unknown = {}) => ({
  ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve(''), blob: () => Promise.resolve(new Blob()),
  headers: { get: () => null },
})

let fetchFn: ReturnType<typeof vi.fn>
const sentHeaders = (i = 0) => (fetchFn.mock.calls[i][1] as RequestInit).headers as Record<string, string>

beforeEach(() => {
  clerk.signedIn = false
  clerk.token = 'tok-123'
  flags.enabled = true
  setTokenGetter(null)
  fetchFn = vi.fn(() => Promise.resolve(ok()))
  vi.stubGlobal('fetch', fetchFn)
})
afterEach(() => vi.unstubAllGlobals())

describe('AuthGate', () => {
  it('shows the sign-in screen, and nothing of the app, to signed-out visitors', () => {
    render(<AuthGate><p>secret app</p></AuthGate>)
    expect(screen.getByTestId('clerk-sign-in')).toBeInTheDocument()
    expect(screen.queryByText('secret app')).not.toBeInTheDocument()
  })

  it('shows the app to signed-in users and gives the API client their token', async () => {
    clerk.signedIn = true
    render(<AuthGate><p>secret app</p></AuthGate>)
    expect(screen.getByText('secret app')).toBeInTheDocument()
    expect(screen.queryByTestId('clerk-sign-in')).not.toBeInTheDocument()
    expect(await getAuthToken()).toBe('tok-123')
  })

  it('in local mode (no Clerk key) just renders the app', () => {
    flags.enabled = false
    render(<AuthGate><p>secret app</p></AuthGate>)
    expect(screen.getByText('secret app')).toBeInTheDocument()
    expect(screen.queryByTestId('clerk-sign-in')).not.toBeInTheDocument()
  })
})

describe('UserMenu', () => {
  it('shows the Clerk account button when auth is on, nothing in local mode', () => {
    const { rerender } = render(<UserMenu />)
    expect(screen.getByTestId('clerk-user-button')).toBeInTheDocument()
    flags.enabled = false
    rerender(<UserMenu />)
    expect(screen.queryByTestId('clerk-user-button')).not.toBeInTheDocument()
  })
})

describe('API client authentication', () => {
  it('sends the session token as a Bearer header on every API call', async () => {
    setTokenGetter(() => Promise.resolve('tok-abc'))
    await getRun('t-1')
    expect(sentHeaders().Authorization).toBe('Bearer tok-abc')
    expect(sentHeaders()['Content-Type']).toBe('application/json')
  })

  it('also sends it for POSTs and for export downloads', async () => {
    setTokenGetter(() => Promise.resolve('tok-abc'))
    await startCheckout('team')
    expect(sentHeaders().Authorization).toBe('Bearer tok-abc')
    fetchFn.mockClear()
    await exportRun('t-1', 'json', ['tasks'])
    expect((fetchFn.mock.calls[0][1] as RequestInit).headers).toEqual({ Authorization: 'Bearer tok-abc' })
  })

  it('sends no Authorization header when signed out or in local mode', async () => {
    await getRun('t-1')
    expect(sentHeaders()).not.toHaveProperty('Authorization')
  })

  it('fetches a fresh token for each call (Clerk tokens are short-lived)', async () => {
    let n = 0
    setTokenGetter(() => Promise.resolve(`tok-${++n}`))
    await getRun('a')
    await getRun('b')
    expect([sentHeaders(0).Authorization, sentHeaders(1).Authorization]).toEqual(['Bearer tok-1', 'Bearer tok-2'])
  })
})

describe('API errors', () => {
  const failWith = (status: number, body: unknown) =>
    fetchFn.mockResolvedValueOnce({ ok: false, status, text: () => Promise.resolve(JSON.stringify(body)) })

  it('keeps the status and parsed detail on the error', async () => {
    failWith(401, { detail: 'Session expired' })
    const err = await getRun('t-1').catch(e => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 401, detail: 'Session expired' })
    expect(describeError(err)).toBe('Session expired')
  })

  it('turns the 402 limit response into a readable message and is recognised as the limit', async () => {
    failWith(402, { detail: { code: 'free_limit_reached', message: 'All free runs used', usage: {} } })
    const err = await getRun('t-1').catch(e => e)
    expect(isLimitReached(err)).toBe(true)
    expect(describeError(err)).toBe('All free runs used')
  })

  it('other errors are not mistaken for the limit', async () => {
    failWith(500, { detail: 'boom' })
    expect(isLimitReached(await getRun('t-1').catch(e => e))).toBe(false)
    expect(isLimitReached(new Error('x'))).toBe(false)
  })

  it('copes with a non-JSON error body', async () => {
    fetchFn.mockResolvedValueOnce({ ok: false, status: 502, text: () => Promise.resolve('Bad gateway') })
    const err = await getRun('t-1').catch(e => e)
    expect(err).toMatchObject({ status: 502, message: 'Bad gateway' })
    await waitFor(() => expect(describeError(err)).toBe('Bad gateway'))
  })
})
