import type { ExistingMatch, Requirement } from '../types'
import RequirementCard from './RequirementCard'
import ExistingMatchCard from './ExistingMatchCard'
import EmptyState from './EmptyState'

interface Props {
  title: string
  items: Requirement[]
  /** Generated items dropped because they duplicate existing requirements. */
  existing?: ExistingMatch[]
}

export default function StagePanel({ title, items, existing = [] }: Props) {
  return (
    <section aria-label={title} className="flex-1 min-w-0">
      <div className="flex items-baseline justify-between mb-4">
        <h2 className="font-display font-semibold text-lg text-ink">{title}</h2>
        <span className="text-xs text-muted">{items.length} {items.length === 1 ? 'item' : 'items'}</span>
      </div>

      {items.length === 0 && existing.length === 0 ? (
        <EmptyState message={`No ${title.toLowerCase()} generated`} />
      ) : (
        <div className="space-y-3">
          {items.map(req => (
            <RequirementCard key={req.id} req={req} />
          ))}
          {items.length === 0 && (
            <p className="text-sm text-muted py-2">
              Every generated item matched an existing requirement, so none were added.
            </p>
          )}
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
