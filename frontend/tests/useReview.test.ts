import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { INITIAL_REVIEW_STATE, reviewReducer, useReview } from '../src/hooks/useReview'
import type { Requirement } from '../src/types'

const req = (id: string): Requirement => ({
  id, level: 'user_story', title: id, description: 'd',
  parent_ids: [], source_ids: [], is_existing: false, is_moved: false,
})
const items = [req('US-001'), req('US-002'), req('US-003')]

describe('useReview', () => {
  it('starts with no decisions', () => {
    const { result } = renderHook(() => useReview(items))
    expect(result.current.decisions).toEqual([])
    expect(result.current.decidedCount).toBe(0)
    expect(result.current.undecidedCount).toBe(3)
  })

  it('accumulates approve / reject / edit decisions', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.approve('US-001'))
    act(() => result.current.reject('US-002', 'Too broad'))
    act(() => result.current.edit('US-003', { title: 'New' }, 'tweaked'))

    expect(result.current.decidedCount).toBe(3)
    expect(result.current.undecidedCount).toBe(0)
    expect(result.current.decisions).toEqual([
      { id: 'US-001', action: 'approve' },
      { id: 'US-002', action: 'reject', reason: 'Too broad' },
      { id: 'US-003', action: 'edit', edits: { title: 'New' }, reason: 'tweaked' },
    ])
  })

  it('submit payload follows item order, not the order decisions were made in', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.approve('US-003'))
    act(() => result.current.approve('US-001'))
    expect(result.current.decisions.map(d => d.id)).toEqual(['US-001', 'US-003'])
  })

  it('a later decision replaces an earlier one for the same item', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.approve('US-001'))
    act(() => result.current.reject('US-001', 'changed my mind'))
    expect(result.current.decisions).toEqual([{ id: 'US-001', action: 'reject', reason: 'changed my mind' }])
  })

  it('clear removes a decision (undo)', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.approve('US-001'))
    act(() => result.current.clear('US-001'))
    expect(result.current.decisions).toEqual([])
    expect(result.current.byId['US-001']).toBeUndefined()
  })

  it('selection: toggle, select all, clear', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.toggleSelect('US-002'))
    expect(result.current.selected).toEqual(['US-002'])
    act(() => result.current.toggleSelect('US-002'))
    expect(result.current.selected).toEqual([])
    act(() => result.current.selectAll())
    expect(result.current.selected).toEqual(['US-001', 'US-002', 'US-003'])
    expect(result.current.allSelected).toBe(true)
    act(() => result.current.clearSelection())
    expect(result.current.selected).toEqual([])
    expect(result.current.allSelected).toBe(false)
  })

  it('bulk approve applies to the selected items only, then clears the selection', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => { result.current.toggleSelect('US-001'); result.current.toggleSelect('US-003') })
    act(() => result.current.bulkApprove())
    expect(result.current.decisions).toEqual([
      { id: 'US-001', action: 'approve' },
      { id: 'US-003', action: 'approve' },
    ])
    expect(result.current.selected).toEqual([])
  })

  it('bulk reject needs a reason, and applies it to every selected item', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.selectAll())
    act(() => result.current.bulkReject('   '))
    expect(result.current.decisions).toEqual([])               // blank reason → ignored
    expect(result.current.selected).toHaveLength(3)             // selection kept so the user can retry

    act(() => result.current.bulkReject('Out of scope'))
    expect(result.current.decisions.map(d => [d.id, d.action, d.reason])).toEqual([
      ['US-001', 'reject', 'Out of scope'],
      ['US-002', 'reject', 'Out of scope'],
      ['US-003', 'reject', 'Out of scope'],
    ])
  })

  it('bulk actions overwrite earlier individual decisions on those items', () => {
    const { result } = renderHook(() => useReview(items))
    act(() => result.current.edit('US-001', { title: 'x' }))
    act(() => result.current.toggleSelect('US-001'))
    act(() => result.current.bulkApprove())
    expect(result.current.byId['US-001']).toEqual({ id: 'US-001', action: 'approve' })
  })
})

describe('reviewReducer', () => {
  it('does not mutate the previous state', () => {
    const before = INITIAL_REVIEW_STATE
    reviewReducer(before, { type: 'decide', decision: { id: 'A', action: 'approve' } })
    expect(before).toEqual({ decisions: {}, selected: [] })
  })

  it('reset returns to the initial state', () => {
    const s = reviewReducer(INITIAL_REVIEW_STATE, { type: 'decide', decision: { id: 'A', action: 'approve' } })
    expect(reviewReducer(s, { type: 'reset' })).toEqual(INITIAL_REVIEW_STATE)
  })
})
