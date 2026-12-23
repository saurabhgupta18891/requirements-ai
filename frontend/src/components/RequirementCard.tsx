import type { Requirement, ReviewDecision, ReviewStatus } from '../types'
import { getReviewStatus } from '../utils/status'
import PriorityBadge from './PriorityBadge'
import StatusBadge, { STATUS_META } from './StatusBadge'

/** Review controls shown on a card while its stage is waiting for a decision. */
export interface ReviewControls {
  decision?: ReviewDecision
  selected: boolean
  onToggleSelect: () => void
  onApprove: () => void
  onOpen: () => void
  onUndo: () => void
}

/** Status shown while reviewing: undecided is "pending"; an edit counts as approved. */
export function statusFromDecision(decision?: ReviewDecision): ReviewStatus {
  if (!decision) return 'pending'
  return decision.action === 'reject' ? 'rejected' : 'approved'
}

export default function RequirementCard({ req, review }: { req: Requirement; review?: ReviewControls }) {
  const status = review ? statusFromDecision(review.decision) : getReviewStatus(req)
  const edited = review?.decision?.action === 'edit'
  const comment = review?.decision?.reason ?? req.review_comment

  return (
    <div
      data-testid="requirement-card"
      className={`bg-white rounded-lg border border-border border-l-4 ${STATUS_META[status].border} p-4 space-y-2 transition-colors duration-150`}
    >
      <div className="flex items-center gap-2 flex-wrap">
        {review && (
          <input type="checkbox" aria-label={`Select ${req.id}`} checked={review.selected} onChange={review.onToggleSelect} />
        )}
        <span className="font-mono text-xs text-muted bg-surface px-2 py-0.5 rounded">
          {req.id}
        </span>
        <StatusBadge status={status} />
        {edited && (
          <span className="font-mono text-[11px] px-2 py-0.5 rounded font-medium bg-amber-50 text-pending">edited</span>
        )}
        <PriorityBadge priority={req.priority} />
        {req.service && (
          <span className="text-xs text-muted">{req.service}</span>
        )}
      </div>
      <h3 className="font-medium text-sm text-ink leading-snug">{req.title}</h3>
      <p className="text-sm text-slate-600 leading-relaxed">{req.description}</p>
      {req.acceptance_criteria && (
        <div className="text-xs border-t border-border pt-2 mt-1 text-slate-600">
          <span className="font-medium text-ink">AC: </span>
          {req.acceptance_criteria}
        </div>
      )}
      {req.rationale && (
        <div className="text-xs text-slate-600">
          <span className="font-medium text-ink">Why: </span>
          {req.rationale}
        </div>
      )}
      {comment && (
        <div className="text-xs text-slate-600">
          <span className="font-medium text-ink">{status === 'rejected' ? 'Rejected: ' : 'Reviewer: '}</span>
          {comment}
        </div>
      )}

      {review && (
        <div className="flex items-center justify-end gap-2 pt-1">
          {review.decision && (
            <button type="button" onClick={review.onUndo} className="text-xs text-muted hover:text-ink underline">
              Undo
            </button>
          )}
          {!review.decision && (
            <button type="button" onClick={review.onApprove}
              className="text-xs px-3 py-1 rounded-md border border-approved text-approved hover:bg-emerald-50">
              Approve
            </button>
          )}
          <button type="button" onClick={review.onOpen}
            className="text-xs px-3 py-1 rounded-md border border-cobalt text-cobalt hover:bg-cobalt-light">
            Review →
          </button>
        </div>
      )}
    </div>
  )
}
