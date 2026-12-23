import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import StatusBadge, { STATUS_META } from '../src/components/StatusBadge'
import type { ReviewStatus } from '../src/types'

const CASES: Array<[ReviewStatus, string, string]> = [
  ['pending', 'pending', 'text-pending'],
  ['approved', 'approved', 'text-approved'],
  ['rejected', 'rejected', 'text-rejected'],
  ['existing', 'existing', 'text-existing'],
  ['ai-generated', 'AI-generated', 'text-cobalt'],
]

describe('StatusBadge', () => {
  it.each(CASES)('renders %s with label "%s" and colour class %s', (status, label, colorClass) => {
    render(<StatusBadge status={status} />)
    const badge = screen.getByText(label)
    expect(badge).toHaveAttribute('data-status', status)
    expect(badge.className).toContain(colorClass)
  })

  it('covers exactly the five statuses', () => {
    expect(Object.keys(STATUS_META).sort()).toEqual(
      ['pending', 'approved', 'rejected', 'existing', 'ai-generated'].sort()
    )
  })

  it('uses a distinct left-border colour per status', () => {
    const borders = Object.values(STATUS_META).map(m => m.border)
    expect(new Set(borders).size).toBe(borders.length)
  })
})
