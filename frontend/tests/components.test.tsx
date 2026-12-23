import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import EmptyState from '../src/components/EmptyState'
import GenerateButton from '../src/components/GenerateButton'
import PipelineSidebar from '../src/components/PipelineSidebar'
import StagePanel from '../src/components/StagePanel'
import { isInProgress } from '../src/hooks/useRun'
import type { Requirement } from '../src/types'

const req = (id: string): Requirement => ({
  id, level: 'task', title: `Title ${id}`, description: 'd',
  parent_ids: [], source_ids: [], is_existing: false, is_moved: false,
})

describe('GenerateButton', () => {
  it('calls onClick', async () => {
    const onClick = vi.fn()
    render(<GenerateButton onClick={onClick}>Go</GenerateButton>)
    await userEvent.click(screen.getByRole('button', { name: 'Go' }))
    expect(onClick).toHaveBeenCalledOnce()
  })

  it('is disabled and relabelled while loading', async () => {
    const onClick = vi.fn()
    render(<GenerateButton onClick={onClick} loading>Go</GenerateButton>)
    const btn = screen.getByRole('button', { name: 'Generating…' })
    expect(btn).toBeDisabled()
    expect(btn).toHaveAttribute('aria-busy', 'true')
    await userEvent.click(btn)
    expect(onClick).not.toHaveBeenCalled()
  })
})

describe('EmptyState', () => {
  it('shows only the message without a handler', () => {
    render(<EmptyState message="Nothing here" />)
    expect(screen.getByText('Nothing here')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('shows a Generate CTA when a handler is given', async () => {
    const onGenerate = vi.fn()
    render(<EmptyState message="Nothing here" onGenerate={onGenerate} />)
    await userEvent.click(screen.getByRole('button', { name: 'Generate' }))
    expect(onGenerate).toHaveBeenCalledOnce()
  })
})

describe('PipelineSidebar', () => {
  const counts = { user_stories: 3, tasks: 0, acceptance_criteria: 0 }

  it('shows counts, with a dash for empty stages', () => {
    render(<PipelineSidebar counts={counts} featureRequestCount={2} active="user_stories" onSelect={() => {}} />)
    expect(screen.getByRole('button', { name: /User Stories/ })).toHaveTextContent('3')
    expect(screen.getByRole('button', { name: /Tasks/ })).toHaveTextContent('—')
  })

  it('marks the active stage and reports selection', async () => {
    const onSelect = vi.fn()
    render(<PipelineSidebar counts={counts} featureRequestCount={2} active="user_stories" onSelect={onSelect} />)
    expect(screen.getByRole('button', { name: /User Stories/ })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(screen.getByRole('button', { name: /Tasks/ }))
    expect(onSelect).toHaveBeenCalledWith('tasks')
  })
})

describe('StagePanel', () => {
  it('renders a card per item', () => {
    render(<StagePanel title="Tasks" items={[req('TASK-001'), req('TASK-002')]} />)
    expect(screen.getAllByTestId('requirement-card')).toHaveLength(2)
    expect(screen.getByText('2 items')).toBeInTheDocument()
  })

  it('renders the empty state with no items', () => {
    render(<StagePanel title="Tasks" items={[]} />)
    expect(screen.getByText('No tasks generated')).toBeInTheDocument()
  })
})

describe('useRun polling rule', () => {
  it('polls while generating, not when done or paused for review', () => {
    expect(isInProgress('running')).toBe(true)
    expect(isInProgress('pending')).toBe(true)
    expect(isInProgress('completed')).toBe(false)
    expect(isInProgress('interrupted')).toBe(false)
    expect(isInProgress(undefined)).toBe(false)
  })
})
