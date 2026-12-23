import type { ExistingMatch, Requirement } from '../types'
import RequirementCard, { type ReviewControls } from './RequirementCard'
import ExistingMatchCard from './ExistingMatchCard'
import EmptyState from './EmptyState'

interface Props {
  title: string
  items: Requirement[]
  /** Generated items dropped because they duplicate existing requirements. */
  existing?: ExistingMatch[]
  /** Items a reviewer rejected; shown separately, never passed to the next stage. */
  rejected?: Requirement[]
  /** When set, each card gets approve / review controls. */
  getReview?: (req: Requirement) => ReviewControls
  /** Test cases per requirement id; shows an "N tests" marker on the card. */
  testCounts?: Record<string, number>
}

export default function StagePanel({ title, items, existing = [], rejected = [], getReview, testCounts }: Props) {
  return (
    <section aria-label={title} className="flex-1 min-w-0">
      <div className="flex items-baseline justify-between mb-4">
        <h2 className="font-display font-semibold text-lg text-ink">{title}</h2>
        <span className="text-xs text-muted">{items.length} {items.length === 1 ? 'item' : 'items'}</span>
      </div>

      {items.length === 0 && existing.length === 0 && rejected.length === 0 ? (
        <EmptyState message={`No ${title.toLowerCase()} generated`} />
      ) : (
        <div className="space-y-3">
          {items.map(req => (
            <RequirementCard key={req.id} req={req} review={getReview?.(req)} testCount={testCounts?.[req.id]} />
          ))}
          {items.length === 0 && existing.length > 0 && (
            <p className="text-sm text-muted py-2">
              Every generated item matched an existing requirement, so none were added.
            </p>
          )}
          {items.length === 0 && existing.length === 0 && rejected.length > 0 && (
            <p className="text-sm text-muted py-2">Every item was rejected in review, so nothing moves on to the next stage.</p>
          )}
        </div>
      )}

      {rejected.length > 0 && (
        <div className="mt-8" data-testid="rejected-section">
          <h3 className="font-display font-medium text-sm text-ink mb-1">Rejected in review ({rejected.length})</h3>
          <p className="text-xs text-muted mb-3">Held back — these were not passed to the next stage.</p>
          <div className="space-y-3">
            {rejected.map(req => (
              <RequirementCard key={req.id} req={req} />
            ))}
          </div>
        </div>
      )}

      {existing.length > 0 && (
        <div className="mt-8" data-testid="existing-matches-section">
          <h3 className="font-display font-medium text-sm text-ink mb-1">
            Matched existing requirements ({existing.length})
          </h3>
          <p className="text-xs text-muted mb-3">
            These generated items duplicated requirements that already exist, so they were left out of the list above.
          </p>
          <div className="space-y-3">
            {existing.map(m => (
              <ExistingMatchCard key={`${m.generated_id}-${m.existing_id}`} match={m} />
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
