import { useCallback, useMemo, useReducer } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { resumeRun } from '../utils/api'
import type { Requirement, ReviewDecision } from '../types'

export interface ReviewState {
  /** Decisions made so far, keyed by requirement id. */
  decisions: Record<string, ReviewDecision>
  /** Ids ticked for a bulk action. */
  selected: string[]
}

export type ReviewEvent =
  | { type: 'decide'; decision: ReviewDecision }
  | { type: 'clear'; id: string }
  | { type: 'toggleSelect'; id: string }
  | { type: 'selectAll'; ids: string[] }
  | { type: 'clearSelection' }
  | { type: 'bulk'; action: 'approve' | 'reject'; reason?: string }
  | { type: 'reset' }

export const INITIAL_REVIEW_STATE: ReviewState = { decisions: {}, selected: [] }

/** Pure reducer so the decision logic can be tested without React. */
export function reviewReducer(state: ReviewState, event: ReviewEvent): ReviewState {
  switch (event.type) {
    case 'decide':
      return { ...state, decisions: { ...state.decisions, [event.decision.id]: event.decision } }
    case 'clear': {
      const { [event.id]: _removed, ...rest } = state.decisions
      return { ...state, decisions: rest }
    }
    case 'toggleSelect':
      return {
        ...state,
        selected: state.selected.includes(event.id)
          ? state.selected.filter(i => i !== event.id)
          : [...state.selected, event.id],
      }
    case 'selectAll':
      return { ...state, selected: event.ids }
    case 'clearSelection':
      return { ...state, selected: [] }
    case 'bulk': {
      if (event.action === 'reject' && !event.reason?.trim()) return state // a reason is mandatory
      const next = { ...state.decisions }
      for (const id of state.selected) {
        next[id] =
          event.action === 'approve'
            ? { id, action: 'approve' }
            : { id, action: 'reject', reason: event.reason!.trim() }
      }
      return { decisions: next, selected: [] }
    }
    case 'reset':
      return INITIAL_REVIEW_STATE
  }
}

/** Collects review decisions for the pending items of one stage. */
export function useReview(items: Requirement[]) {
  const [state, dispatch] = useReducer(reviewReducer, INITIAL_REVIEW_STATE)

  const approve = useCallback((id: string) => dispatch({ type: 'decide', decision: { id, action: 'approve' } }), [])
  const reject = useCallback(
    (id: string, reason: string) => dispatch({ type: 'decide', decision: { id, action: 'reject', reason } }),
    []
  )
  const edit = useCallback(
    (id: string, edits: NonNullable<ReviewDecision['edits']>, reason?: string) =>
      dispatch({ type: 'decide', decision: { id, action: 'edit', edits, ...(reason ? { reason } : {}) } }),
    []
  )
  const clear = useCallback((id: string) => dispatch({ type: 'clear', id }), [])
  const toggleSelect = useCallback((id: string) => dispatch({ type: 'toggleSelect', id }), [])
  const selectAll = useCallback(() => dispatch({ type: 'selectAll', ids: items.map(i => i.id) }), [items])
  const clearSelection = useCallback(() => dispatch({ type: 'clearSelection' }), [])
  const bulkApprove = useCallback(() => dispatch({ type: 'bulk', action: 'approve' }), [])
  const bulkReject = useCallback((reason: string) => dispatch({ type: 'bulk', action: 'reject', reason }), [])

  /** Decisions in item order — the payload sent to POST /resume. */
  const decisions = useMemo(
    () => items.map(i => state.decisions[i.id]).filter((d): d is ReviewDecision => !!d),
    [items, state.decisions]
  )

  return {
    decisions,
    byId: state.decisions,
    selected: state.selected,
    decidedCount: decisions.length,
    undecidedCount: items.length - decisions.length,
    allSelected: items.length > 0 && state.selected.length === items.length,
    approve, reject, edit, clear, toggleSelect, selectAll, clearSelection, bulkApprove, bulkReject,
  }
}

/** Submits decisions; on success the run is refetched so the UI shows the next stage. */
export function useSubmitReview(threadId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (decisions: ReviewDecision[]) => resumeRun(threadId, decisions),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['run', threadId] })
      queryClient.invalidateQueries({ queryKey: ['runs'] })
    },
  })
}
