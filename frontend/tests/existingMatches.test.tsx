import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ExistingMatchCard, { formatSimilarity } from '../src/components/ExistingMatchCard'
import PipelineSidebar from '../src/components/PipelineSidebar'
import StagePanel from '../src/components/StagePanel'
import PipelineView from '../src/pages/PipelineView'
import type { ExistingMatch, Requirement, RunDetail } from '../src/types'

const match = (over: Partial<ExistingMatch> = {}): ExistingMatch => ({
  level: 'user_story',
  generated_id: 'US-001',
  generated_title: 'Reset password by email',
  generated_description: 'As a user, I want to reset my password via an emailed link.',
  existing_id: 'EX-US-002',
  existing_title: 'Password reset by email',
  similarity: 0.863,
  ...over,
})

const story = (id: string): Requirement => ({
  id, level: 'user_story', title: `Story ${id}`, description: 'As a user…', priority: 'MUST',
  parent_ids: ['FR-001'], source_ids: [], is_existing: false, is_moved: false,
})

describe('ExistingMatchCard', () => {
  it('shows the dropped item, the existing requirement it matched and the similarity', () => {
    render(<ExistingMatchCard match={match()} />)
    const card = screen.getByTestId('existing-match-card')
    expect(within(card).getByText('US-001')).toBeInTheDocument()
    expect(within(card).getByText('Reset password by email')).toBeInTheDocument()
    expect(within(card).getByText('existing').className).toContain('text-existing')
    expect(within(card).getByText('86% similar')).toBeInTheDocument()
    expect(within(card).getByText('EX-US-002')).toBeInTheDocument()
    expect(card).toHaveTextContent('Password reset by email')
    expect(card.className).toContain('border-l-existing')
  })

  it('omits the existing title when the backend did not send one', () => {
    render(<ExistingMatchCard match={match({ existing_title: null })} />)
    expect(screen.getByTestId('existing-match-card')).toHaveTextContent(/Already exists as\s*EX-US-002$/)
  })

  it('formats similarity as a rounded percentage', () => {
    expect(formatSimilarity(0.924)).toBe('92%')
    expect(formatSimilarity(0.995)).toBe('100%')
  })
})

describe('StagePanel with existing matches', () => {
  it('lists kept items and a separate "Matched existing" section', () => {
    render(<StagePanel title="User Stories" items={[story('US-002')]} existing={[match(), match({ generated_id: 'US-003' })]} />)
    expect(screen.getAllByTestId('requirement-card')).toHaveLength(1)
    expect(screen.getAllByTestId('existing-match-card')).toHaveLength(2)
    expect(screen.getByText('Matched existing requirements (2)')).toBeInTheDocument()
  })

  it('explains the situation when every item matched, instead of the generic empty state', () => {
    render(<StagePanel title="User Stories" items={[]} existing={[match()]} />)
    expect(screen.getByText(/Every generated item matched an existing requirement/)).toBeInTheDocument()
    expect(screen.queryByText('No user stories generated')).not.toBeInTheDocument()
  })

  it('shows no matches section when there are none', () => {
    render(<StagePanel title="User Stories" items={[story('US-001')]} />)
    expect(screen.queryByTestId('existing-matches-section')).not.toBeInTheDocument()
  })

  it('still shows the empty state with no items and no matches', () => {
    render(<StagePanel title="Tasks" items={[]} existing={[]} />)
    expect(screen.getByText('No tasks generated')).toBeInTheDocument()
  })
})

describe('PipelineSidebar existing counts', () => {
  const counts = { user_stories: 2, tasks: 5, acceptance_criteria: 20 }

  it('shows "+N existing" only for stages that had matches', () => {
    render(
      <PipelineSidebar counts={counts} existingCounts={{ user_stories: 2 }} featureRequestCount={1}
        active="user_stories" onSelect={() => {}} />
    )
    expect(screen.getByRole('button', { name: /User Stories/ })).toHaveTextContent('+2 existing')
    expect(screen.getByRole('button', { name: /Tasks/ })).not.toHaveTextContent('existing')
  })

  it('works without the prop (runs saved before matches were stored)', () => {
    render(<PipelineSidebar counts={counts} featureRequestCount={1} active="tasks" onSelect={() => {}} />)
    expect(screen.queryByText(/existing/)).not.toBeInTheDocument()
  })
})

describe('PipelineView page (mocked API)', () => {
  const run = (over: Partial<RunDetail> = {}): RunDetail => ({
    thread_id: 't-1', created_at: null, status: 'completed', product_name: 'Acme', model_alias: 'gpt-4.1',
    stories_count: 1, tasks_count: 0, ac_count: 0, duration_ms: 10,
    feature_requests: [], user_stories: [story('US-002')], tasks: [], acceptance_criteria: [],
    ...over,
  })

  const mount = (body: RunDetail) => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve('') })))
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/run/t-1']}>
          <Routes><Route path="/run/:threadId" element={<PipelineView />} /></Routes>
        </MemoryRouter>
      </QueryClientProvider>
    )
  }

  beforeEach(() => vi.unstubAllGlobals())
  afterEach(() => vi.unstubAllGlobals())

  it('shows dropped duplicates for the stage that has them', async () => {
    mount(run({ existing_matches: { user_stories_existing: [match(), match({ generated_id: 'US-003' })] } }))
    expect(await screen.findByText('Matched existing requirements (2)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /User Stories/ })).toHaveTextContent('+2 existing')
  })

  it("shows a stage's matches only on that stage's tab", async () => {
    mount(run({ existing_matches: { tasks_existing: [match({ level: 'task', generated_id: 'TASK-004', existing_id: 'EX-TASK-001' })] } }))
    await screen.findByText('Story US-002')
    expect(screen.queryByTestId('existing-matches-section')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Tasks/ }))
    expect(await screen.findByText('Matched existing requirements (1)')).toBeInTheDocument()
    expect(screen.getByText('EX-TASK-001')).toBeInTheDocument()
  })

  it('renders runs saved before matches were stored (no existing_matches field)', async () => {
    mount(run())
    expect(await screen.findByText('Story US-002')).toBeInTheDocument()
    expect(screen.queryByTestId('existing-matches-section')).not.toBeInTheDocument()
  })
})
