import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import RequirementCard from '../src/components/RequirementCard'
import { getReviewStatus } from '../src/utils/status'
import type { Requirement } from '../src/types'

const base: Requirement = {
  id: 'US-001',
  level: 'user_story',
  title: 'Log in with email',
  description: 'As a user, I want to log in, so that I can reach my data',
  priority: 'MUST',
  parent_ids: ['FR-001'],
  source_ids: [],
  is_existing: false,
  is_moved: false,
}

describe('RequirementCard', () => {
  it('renders id, title, description and priority', () => {
    render(<RequirementCard req={base} />)
    expect(screen.getByText('US-001')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Log in with email' })).toBeInTheDocument()
    expect(screen.getByText(/As a user, I want to log in/)).toBeInTheDocument()
    expect(screen.getByText('MUST')).toBeInTheDocument()
  })

  it('shows AI-generated (blue) by default', () => {
    render(<RequirementCard req={base} />)
    const badge = screen.getByText('AI-generated')
    expect(badge.className).toContain('text-cobalt')
    expect(screen.getByTestId('requirement-card').className).toContain('border-l-cobalt')
  })

  it('shows existing (purple) when dedup marked it existing', () => {
    render(<RequirementCard req={{ ...base, is_existing: true }} />)
    expect(screen.getByText('existing').className).toContain('text-existing')
    expect(screen.getByTestId('requirement-card').className).toContain('border-l-existing')
  })

  it.each([
    ['approved', 'text-approved', 'border-l-approved'],
    ['rejected', 'text-rejected', 'border-l-rejected'],
    ['pending', 'text-pending', 'border-l-pending'],
  ] as const)('review decision %s overrides provenance', (review_status, textClass, borderClass) => {
    render(<RequirementCard req={{ ...base, is_existing: true, review_status }} />)
    expect(screen.getByText(review_status).className).toContain(textClass)
    expect(screen.getByTestId('requirement-card').className).toContain(borderClass)
  })

  it('renders optional acceptance criteria, rationale and service only when present', () => {
    const { rerender } = render(<RequirementCard req={base} />)
    expect(screen.queryByText(/AC:/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Why:/)).not.toBeInTheDocument()

    rerender(
      <RequirementCard
        req={{ ...base, acceptance_criteria: 'Given x', rationale: 'Core path', service: 'auth-service' }}
      />
    )
    expect(screen.getByText(/AC:/)).toBeInTheDocument()
    expect(screen.getByText(/Why:/)).toBeInTheDocument()
    expect(screen.getByText('auth-service')).toBeInTheDocument()
  })

  it('omits the priority badge when there is no priority', () => {
    render(<RequirementCard req={{ ...base, priority: undefined }} />)
    expect(screen.queryByText('MUST')).not.toBeInTheDocument()
  })
})

describe('getReviewStatus', () => {
  it('prefers review_status, then is_existing, then ai-generated', () => {
    expect(getReviewStatus({ is_existing: true, review_status: 'rejected' })).toBe('rejected')
    expect(getReviewStatus({ is_existing: true })).toBe('existing')
    expect(getReviewStatus({ is_existing: false })).toBe('ai-generated')
  })
})
