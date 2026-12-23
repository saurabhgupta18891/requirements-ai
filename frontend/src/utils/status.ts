import type { Requirement, ReviewStatus } from '../types'

/**
 * Status shown on a requirement card.
 * A recorded review decision wins; otherwise the item is "existing" when dedup matched it
 * to a known requirement, and "ai-generated" (not yet reviewed) by default.
 */
export function getReviewStatus(req: Pick<Requirement, 'is_existing' | 'review_status'>): ReviewStatus {
  if (req.review_status) return req.review_status
  if (req.is_existing) return 'existing'
  return 'ai-generated'
}

/** Label for a run's overall status. */
export function runStatusLabel(status: string): string {
  return status === 'interrupted' ? 'awaiting review' : status
}
