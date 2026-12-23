import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PipelineView from '../src/pages/PipelineView'
import Dashboard from '../src/pages/Dashboard'
import { buildStartRunPayload, describeError, resumeRun } from '../src/utils/api'
import { runStatusLabel } from '../src/utils/status'
import type { Requirement, RunDetail } from '../src/types'

const story = (id: string, title = `Story ${id}`): Requirement => ({
  id, level: 'user_story', title, description: 'As a user…', priority: 'MUST',
  parent_ids: ['FR-001'], source_ids: [], is_existing: false, is_moved: false,
})

const stories = [story('US-001'), story('US-002'), story('US-003')]

const pausedRun = (over: Partial<RunDetail> = {}): RunDetail => ({
  thread_id: 't-1', created_at: null, status: 'interrupted', product_name: 'Acme', model_alias: 'gpt-4.1',
  stories_count: 3, tasks_count: 0, ac_count: 0, duration_ms: 10,
  feature_requests: [], user_stories: stories, tasks: [], acceptance_criteria: [],
  pending_review: { stage: 'feature_to_story', state_key: 'user_stories', items: stories },
  ...over,
})

type Handler = (url: string, init?: RequestInit) => unknown

function mockFetch(handler: Handler) {
  const fn = vi.fn((url: string, init?: RequestInit) => {
    const out = handler(url, init) as { status?: number; body: unknown }
    const status = out.status ?? 200
    return Promise.resolve({
      ok: status < 400, status,
      json: () => Promise.resolve(out.body),
      text: () => Promise.resolve(typeof out.body === 'string' ? out.body : JSON.stringify(out.body)),
    })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

function mountRun() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/run/t-1']}>
        <Routes><Route path="/run/:threadId" element={<PipelineView />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

const cards = () => screen.getAllByTestId('requirement-card')
const card = (id: string) => cards().find(c => within(c).queryByText(id))!

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('review flow on the pipeline page', () => {
  it('shows a banner, the toolbar and review controls for the paused stage', async () => {
    mockFetch(() => ({ body: pausedRun() }))
    mountRun()
    expect(await screen.findByRole('status')).toHaveTextContent('Review required')
    expect(screen.getByTestId('review-toolbar')).toBeInTheDocument()
    expect(screen.getByText('awaiting review')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /User Stories/ })).toHaveTextContent('needs review')
    expect(cards()).toHaveLength(3)
    // undecided items are "pending", not "AI-generated"
    expect(within(card('US-001')).getByText('pending')).toBeInTheDocument()
    expect(screen.getByText(/0 of 3 decided/)).toBeInTheDocument()
  })

  it('inline approve marks the card approved and updates the count', async () => {
    mockFetch(() => ({ body: pausedRun() }))
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(within(card('US-001')).getByRole('button', { name: 'Approve' }))
    expect(within(card('US-001')).getByText('approved')).toBeInTheDocument()
    expect(card('US-001').className).toContain('border-l-approved')
    expect(screen.getByText(/1 of 3 decided/)).toBeInTheDocument()
  })

  it('"Review →" opens the modal; rejecting with a reason marks the card rejected; Undo restores it', async () => {
    mockFetch(() => ({ body: pausedRun() }))
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(within(card('US-002')).getByRole('button', { name: 'Review →' }))
    await userEvent.type(screen.getByLabelText(/Comment/), 'Too broad')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(within(card('US-002')).getByText('rejected')).toBeInTheDocument()
    expect(card('US-002').className).toContain('border-l-rejected')
    expect(card('US-002')).toHaveTextContent('Too broad')

    await userEvent.click(within(card('US-002')).getByRole('button', { name: 'Undo' }))
    expect(within(card('US-002')).getByText('pending')).toBeInTheDocument()
  })

  it('an edit shows as approved + edited', async () => {
    mockFetch(() => ({ body: pausedRun() }))
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(within(card('US-003')).getByRole('button', { name: 'Review →' }))
    await userEvent.clear(screen.getByLabelText('Title'))
    await userEvent.type(screen.getByLabelText('Title'), 'Better title')
    await userEvent.click(screen.getByRole('button', { name: /Approve with changes/ }))
    expect(within(card('US-003')).getByText('approved')).toBeInTheDocument()
    expect(within(card('US-003')).getByText('edited')).toBeInTheDocument()
  })

  it('bulk approve / reject act on the selected cards', async () => {
    mockFetch(() => ({ body: pausedRun() }))
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(screen.getByLabelText('Select US-001'))
    await userEvent.click(screen.getByLabelText('Select US-002'))
    await userEvent.click(screen.getByRole('button', { name: 'Approve selected' }))
    expect(within(card('US-001')).getByText('approved')).toBeInTheDocument()
    expect(within(card('US-002')).getByText('approved')).toBeInTheDocument()
    expect(within(card('US-003')).getByText('pending')).toBeInTheDocument()

    await userEvent.click(screen.getByLabelText('Select all'))
    expect(screen.getByRole('button', { name: 'Reject selected' })).toBeDisabled()   // needs a reason
    await userEvent.type(screen.getByLabelText('Reason for bulk reject'), 'Not now')
    await userEvent.click(screen.getByRole('button', { name: 'Reject selected' }))
    expect(cards().every(c => within(c).queryByText('rejected'))).toBe(true)
  })

  it('submits the decisions to /resume in the documented payload shape', async () => {
    const fetchMock = mockFetch((url, init) => {
      if (url.endsWith('/resume')) return { body: { thread_id: 't-1', status: 'completed' } }
      return { body: pausedRun() }
    })
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(within(card('US-001')).getByRole('button', { name: 'Approve' }))
    await userEvent.click(within(card('US-002')).getByRole('button', { name: 'Review →' }))
    await userEvent.type(screen.getByLabelText(/Comment/), 'Too broad')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(screen.getByText(/the other 1 will be approved/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Submit review' }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/resume'))).toBe(true))
    const [, init] = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/resume'))!
    expect(init!.method).toBe('POST')
    expect(JSON.parse(init!.body as string)).toEqual({
      thread_id: 't-1',
      decisions: [
        { id: 'US-001', action: 'approve' },
        { id: 'US-002', action: 'reject', reason: 'Too broad' },
      ],
    })
  })

  it('shows the backend message when the resume is rejected', async () => {
    mockFetch(url => url.endsWith('/resume')
      ? { status: 422, body: { detail: "A reason is required to reject 'US-001'" } }
      : { body: pausedRun() })
    mountRun()
    await screen.findByTestId('review-toolbar')
    await userEvent.click(screen.getByRole('button', { name: 'Submit review' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("A reason is required to reject 'US-001'")
    expect(screen.getByRole('button', { name: 'Submit review' })).toBeEnabled()   // can retry
  })

  it('after the review the next stage is shown for review, with rejected items listed separately', async () => {
    const afterReview = pausedRun({
      user_stories: [story('US-001')],
      rejected_requirements: { user_stories: [{ ...story('US-002'), review_status: 'rejected', review_comment: 'Too broad' }] },
      pending_review: { stage: 'story_to_task', state_key: 'tasks', items: [{ ...story('TASK-001'), level: 'task' }] },
      tasks: [{ ...story('TASK-001'), level: 'task' }],
    })
    mockFetch(() => ({ body: afterReview }))
    mountRun()
    await screen.findByTestId('review-toolbar')
    expect(screen.getByRole('heading', { name: 'Tasks' })).toBeInTheDocument()         // lands on the stage under review
    expect(screen.getByRole('button', { name: /Tasks/ })).toHaveTextContent('needs review')

    await userEvent.click(screen.getByRole('button', { name: /User Stories/ }))          // browse the previous stage
    expect(screen.queryByTestId('review-toolbar')).not.toBeInTheDocument()
    expect(screen.getByText('Rejected in review (1)')).toBeInTheDocument()
    const rejectedSection = screen.getByTestId('rejected-section')
    expect(within(rejectedSection).getByText('rejected')).toBeInTheDocument()
    expect(rejectedSection).toHaveTextContent('Too broad')
  })

  it('a completed run has no review controls', async () => {
    mockFetch(() => ({ body: pausedRun({ status: 'completed', pending_review: null }) }))
    mountRun()
    await screen.findByText('Story US-001')
    expect(screen.queryByTestId('review-toolbar')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Review →' })).not.toBeInTheDocument()
  })
})

describe('review helpers', () => {
  it('buildStartRunPayload only sends hitl_enabled when it is switched on', () => {
    const form = { product_name: 'A', feature_requests_text: 'x' }
    expect(buildStartRunPayload(form).hitl_enabled).toBeUndefined()
    expect(buildStartRunPayload({ ...form, hitl_enabled: true }).hitl_enabled).toBe(true)
  })

  it('resumeRun posts thread id, decisions and optional model', async () => {
    const fetchMock = mockFetch(() => ({ body: { thread_id: 't-1', status: 'completed' } }))
    await resumeRun('t-1', [{ id: 'US-001', action: 'approve' }], 'gpt-4o')
    expect(JSON.parse(fetchMock.mock.calls[0][1]!.body as string)).toEqual({
      thread_id: 't-1', decisions: [{ id: 'US-001', action: 'approve' }], model_alias: 'gpt-4o',
    })
  })

  it('describeError unwraps FastAPI detail and falls back to the raw text', () => {
    expect(describeError(new Error('{"detail":"nope"}'))).toBe('nope')
    expect(describeError(new Error('boom'))).toBe('boom')
    expect(describeError(new Error(''))).toBe('Request failed')
  })

  it('runStatusLabel renames interrupted runs', () => {
    expect(runStatusLabel('interrupted')).toBe('awaiting review')
    expect(runStatusLabel('completed')).toBe('completed')
  })

  it('the dashboard labels a paused run "awaiting review"', async () => {
    mockFetch(() => ({ body: [{
      thread_id: 't-1', created_at: null, status: 'interrupted', product_name: 'Acme', model_alias: null,
      stories_count: 3, tasks_count: 0, ac_count: 0, duration_ms: 1,
    }] }))
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter><Dashboard /></MemoryRouter>
      </QueryClientProvider>
    )
    expect(await screen.findByText('awaiting review')).toBeInTheDocument()
  })
})
