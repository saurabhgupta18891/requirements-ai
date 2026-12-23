import type { Requirement } from '../types'
import RequirementCard from './RequirementCard'
import EmptyState from './EmptyState'

interface Props {
  title: string
  items: Requirement[]
}

export default function StagePanel({ title, items }: Props) {
  return (
    <section aria-label={title} className="flex-1 min-w-0">
      <div className="flex items-baseline justify-between mb-4">
        <h2 className="font-display font-semibold text-lg text-ink">{title}</h2>
        <span className="text-xs text-muted">{items.length} {items.length === 1 ? 'item' : 'items'}</span>
      </div>
      {items.length === 0 ? (
        <EmptyState message={`No ${title.toLowerCase()} generated`} />
      ) : (
        <div className="space-y-3">
          {items.map(req => (
            <RequirementCard key={req.id} req={req} />
          ))}
        </div>
      )}
    </section>
  )
}
