import type { Requirement } from '../types'
import StatusBadge from './StatusBadge'

export default function RequirementCard({ req }: { req: Requirement }) {
  return (
    <div className="bg-white rounded-lg border border-border p-4 space-y-2">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-mono text-xs text-muted bg-surface px-2 py-0.5 rounded">
          {req.id}
        </span>
        <StatusBadge priority={req.priority} />
        {req.service && (
          <span className="text-xs text-muted">{req.service}</span>
        )}
      </div>
      <h3 className="font-medium text-sm text-ink leading-snug">{req.title}</h3>
      <p className="text-sm text-muted leading-relaxed">{req.description}</p>
      {req.acceptance_criteria && (
        <div className="text-xs border-t border-border pt-2 mt-1 text-muted">
          <span className="font-medium text-ink">AC: </span>
          {req.acceptance_criteria}
        </div>
      )}
      {req.rationale && (
        <div className="text-xs text-muted">
          <span className="font-medium text-ink">Why: </span>
          {req.rationale}
        </div>
      )}
    </div>
  )
}
