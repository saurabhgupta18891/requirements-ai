import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import PipelineView from '../src/pages/PipelineView'
import Dashboard from '../src/pages/Dashboard'
import NewRun from '../src/pages/NewRun'
import RequirementCard from '../src/components/RequirementCard'
import ReviewModal, { computeEdits } from '../src/components/ReviewModal'
import { buildStartRunPayload } from '../src/utils/api'
import type { Requirement, RunDetail } from '../src/types'

const base = { parent_ids: [], source_ids: [], is_existing: false, is_moved: false }

const ac = (id: string): Requirement => ({
  ...base, id, level: 'acceptance_criteria', title: `Criterion ${id}`, description: 'Given a, When b, Then c', priority: 'MUST',
})

const tc = (id: string, parent: string, over: Partial<Requirement> = {}): Requirement => ({
  ...base, id, level: 'test_case', title: `Test ${id}`, description: 'Checks the behaviour', priority: 'MUST',
  test_type: 'negative', preconditions: 'A registered user exists',
  steps: [{ action: 'POST wrong password', expected: '401' }, { action: 'Read the body', expected: 'no token' }],
  expected_result: 'HTTP 401 and no token', parent_ids: [parent], ...over,
})

const run = (over: Partial<RunDetail> = {}): RunDetail => ({
  thread_id: 't-1', created_at: null, status: 'completed', product_name: 'Acme', model_alias: 'gpt-4.1',
  stories_count: 0, tasks_count: 0, ac_count: 2, tc_count: 3, duration_ms: 10,
  feature_requests: [], user_stories: [], tasks: [],
  acceptance_criteria: [ac('AC-001'), ac('AC-002')],
  test_cases: [tc('TC-001', 'AC-001'), tc('TC-002', 'AC-001', { test_type: 'edge' }), tc('TC-003', 'AC-002')],
  ...over,
})

function mockFetch(body: unknown) {
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({
    ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)),
  })))
}

function mount(ui: React.ReactElement, path = '/run/t-1') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/run/:threadId" element={ui} />
          <Route path="/" element={ui} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  )
}

beforeEach(() => vi.unstubAllGlobals())
afterEach(() => vi.unstubAllGlobals())

describe('test case card', () => {
  it('shows type, preconditions, numbered steps with expected results, and the overall result', () => {
    render(<RequirementCard req={tc('TC-001', 'AC-001')} />)
    const card = screen.getByTestId('requirement-card')
    expect(within(card).getByText('negative')).toBeInTheDocument()
    expect(within(card).getByText(/A registered user exists/)).toBeInTheDocument()
    const steps = within(card).getAllByRole('listitem')
    expect(steps).toHaveLength(2)
    expect(steps[0]).toHaveTextContent('POST wrong password → 401')
    expect(within(card).getByText(/HTTP 401 and no token/)).toBeInTheDocument()
  })

  it('previews a pending edit on the card', () => {
    const review = {
      decision: { id: 'TC-001', action: 'edit' as const, edits: { title: 'Renamed', steps: [{ action: 'New step', expected: 'ok' }] } },
      selected: false, onToggleSelect: vi.fn(), onApprove: vi.fn(), onOpen: vi.fn(), onUndo: vi.fn(),
    }
    render(<RequirementCard req={tc('TC-001', 'AC-001')} review={review} />)
    const card = screen.getByTestId('requirement-card')
    expect(within(card).getByText('Renamed')).toBeInTheDocument()
    expect(within(card).getAllByRole('listitem')).toHaveLength(1)
    expect(card).toHaveTextContent('New step → ok')
  })

  it('does not render test details for other levels', () => {
    render(<RequirementCard req={ac('AC-001')} />)
    expect(screen.queryByTestId('test-case-details')).not.toBeInTheDocument()
  })

  it('shows "N tests" on a criterion card only when it has tests', () => {
    const { rerender } = render(<RequirementCard req={ac('AC-001')} testCount={2} />)
    expect(screen.getByText('2 tests')).toBeInTheDocument()
    rerender(<RequirementCard req={ac('AC-001')} testCount={1} />)
    expect(screen.getByText('1 test')).toBeInTheDocument()
    rerender(<RequirementCard req={ac('AC-001')} testCount={0} />)
    expect(screen.queryByText(/test/)).not.toBeInTheDocument()
  })
})

describe('pipeline page', () => {
  it('lists Test Cases as the 4th stage with its count and renders its cards', async () => {
    mockFetch(run())
    mount(<PipelineView />)
    const stage = await screen.findByRole('button', { name: /Test Cases/ })
    expect(stage).toHaveTextContent('3')
    await userEvent.click(stage)
    expect(screen.getAllByTestId('requirement-card')).toHaveLength(3)
    expect(screen.getByText('Test TC-002')).toBeInTheDocument()
  })

  it('shows how many tests cover each acceptance criterion', async () => {
    mockFetch(run())
    mount(<PipelineView />)
    await userEvent.click(await screen.findByRole('button', { name: /Acceptance Criteria/ }))
    const cards = screen.getAllByTestId('requirement-card')
    expect(within(cards[0]).getByText('2 tests')).toBeInTheDocument()
    expect(within(cards[1]).getByText('1 test')).toBeInTheDocument()
  })

  it('copes with runs that have no test cases at all (older runs)', async () => {
    mockFetch(run({ test_cases: undefined, tc_count: undefined }))
    mount(<PipelineView />)
    const stage = await screen.findByRole('button', { name: /Test Cases/ })
    expect(stage).toHaveTextContent('—')
    await userEvent.click(stage)
    expect(screen.getByText(/No test cases generated/i)).toBeInTheDocument()
  })

  it('lands on the test case stage when it is the one awaiting review', async () => {
    const items = [tc('TC-001', 'AC-001')]
    mockFetch(run({ status: 'interrupted', test_cases: items, pending_review: { stage: 'ac_to_testcase', state_key: 'test_cases', items } }))
    mount(<PipelineView />)
    expect(await screen.findByRole('status')).toHaveTextContent('Review required')
    expect(screen.getByRole('button', { name: /Test Cases/ })).toHaveTextContent('needs review')
    expect(screen.getByText('Test TC-001')).toBeInTheDocument()
  })
})

describe('dashboard and New Run', () => {
  it('shows the test case count on the run card when there is one', async () => {
    mockFetch([
      { thread_id: 'a', created_at: null, status: 'completed', product_name: 'With', model_alias: null, stories_count: 1, tasks_count: 1, ac_count: 2, tc_count: 4, duration_ms: 1 },
      { thread_id: 'b', created_at: null, status: 'completed', product_name: 'Without', model_alias: null, stories_count: 1, tasks_count: 1, ac_count: 2, duration_ms: 1 },
    ])
    mount(<Dashboard />, '/')
    expect(await screen.findByText('4 test cases')).toBeInTheDocument()
    expect(screen.getAllByText(/test cases/)).toHaveLength(1)
  })

  const form = { product_name: 'Acme', feature_requests_text: 'Login' }

  it('sends tc_enabled=false only when test generation is switched off', () => {
    expect(buildStartRunPayload({ ...form, tc_enabled: false }).tc_enabled).toBe(false)
    expect(buildStartRunPayload({ ...form, tc_enabled: true }).tc_enabled).toBeUndefined()
    expect(buildStartRunPayload(form).tc_enabled).toBeUndefined()
  })

  it('New Run offers "Generate test cases", on by default, and posts the choice', async () => {
    const fetchFn = vi.fn((url: string) => Promise.resolve({
      ok: true, status: 200,
      json: () => Promise.resolve(url.includes('/config') ? { default_model: 'm', allowed_models: [], ia_enabled: false } : { thread_id: 't-9', status: 'completed' }),
      text: () => Promise.resolve(''),
    }))
    vi.stubGlobal('fetch', fetchFn)
    mount(<NewRun />, '/')
    const box = screen.getByRole('checkbox', { name: /Generate test cases/ })
    expect(box).toBeChecked()
    await userEvent.click(box)
    await userEvent.type(screen.getByLabelText(/Product name/i), 'Acme')
    await userEvent.type(screen.getByLabelText(/Feature requests/i), 'Login')
    await userEvent.click(screen.getByRole('button', { name: /Start|Run|Generate requirements/i }))
    await waitFor(() => expect(fetchFn.mock.calls.some(([u]) => String(u).endsWith('/start'))).toBe(true))
    const call = fetchFn.mock.calls.find(([u]) => String(u).endsWith('/start'))!
    expect(JSON.parse((call[1] as RequestInit).body as string).tc_enabled).toBe(false)
  })
})

describe('reviewing a test case', () => {
  const item = tc('TC-001', 'AC-001')

  function setup() {
    const onSubmit = vi.fn()
    render(<ReviewModal item={item} onSubmit={onSubmit} onClose={vi.fn()} />)
    return onSubmit
  }

  it('shows test fields instead of the acceptance criteria box', () => {
    setup()
    expect(screen.getByLabelText('Test type')).toHaveValue('negative')
    expect(screen.getByLabelText('Preconditions')).toHaveValue('A registered user exists')
    expect(screen.getByLabelText('Step 1 action')).toHaveValue('POST wrong password')
    expect(screen.getByLabelText('Step 2 expected')).toHaveValue('no token')
    expect(screen.getByLabelText('Expected result')).toHaveValue('HTTP 401 and no token')
    expect(screen.queryByLabelText('Acceptance criteria')).not.toBeInTheDocument()
  })

  it('approves unchanged without sending edits', async () => {
    const onSubmit = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    expect(onSubmit).toHaveBeenCalledWith({ id: 'TC-001', action: 'approve' })
  })

  it('edits a step, adds one and removes one; only changed fields are sent', async () => {
    const onSubmit = setup()
    const action = screen.getByLabelText('Step 1 action')
    await userEvent.clear(action)
    await userEvent.type(action, 'POST an expired password')
    await userEvent.click(screen.getByRole('button', { name: 'Remove step 2' }))
    await userEvent.click(screen.getByRole('button', { name: '+ Add step' }))
    await userEvent.type(screen.getByLabelText('Step 2 action'), 'Check audit log')
    await userEvent.type(screen.getByLabelText('Step 2 expected'), 'failure recorded')
    await userEvent.click(screen.getByRole('button', { name: /Approve with changes/ }))

    expect(onSubmit).toHaveBeenCalledWith({
      id: 'TC-001', action: 'edit',
      edits: { steps: [{ action: 'POST an expired password', expected: '401' }, { action: 'Check audit log', expected: 'failure recorded' }] },
    })
  })

  it('changing the test type counts as an edit', async () => {
    const onSubmit = setup()
    await userEvent.selectOptions(screen.getByLabelText('Test type'), 'edge')
    await userEvent.click(screen.getByRole('button', { name: /Approve with changes/ }))
    expect(onSubmit).toHaveBeenCalledWith({ id: 'TC-001', action: 'edit', edits: { test_type: 'edge' } })
  })

  it('requires a comment to reject', async () => {
    const onSubmit = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('comment is required')
  })
})

describe('computeEdits for test cases', () => {
  const values = {
    title: item().title, description: 'Checks the behaviour', acceptance_criteria: '', priority: 'MUST', service: '',
    test_type: 'negative', preconditions: 'A registered user exists', expected_result: 'HTTP 401 and no token',
    steps: item().steps!,
  }
  function item() { return tc('TC-001', 'AC-001') }

  it('is empty when nothing changed', () => {
    expect(computeEdits(item(), values)).toEqual({})
  })

  it('ignores blank steps and surrounding whitespace', () => {
    const steps = [...values.steps, { action: '   ', expected: '' }]
    expect(computeEdits(item(), { ...values, steps })).toEqual({})
    expect(computeEdits(item(), { ...values, steps: values.steps.map(s => ({ ...s, action: ` ${s.action} ` })) })).toEqual({})
  })

  it('reports a changed expected result', () => {
    expect(computeEdits(item(), { ...values, expected_result: '401' })).toEqual({ expected_result: '401' })
  })
})
