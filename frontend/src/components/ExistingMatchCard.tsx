import type { ExistingMatch } from '../types'
import StatusBadge, { STATUS_META } from './StatusBadge'

/** Format a 0–1 similarity as a whole percentage. */
export function formatSimilarity(similarity: number): string {
  return `${Math.round(similarity * 100)}%`
}

/** A generated item that duplicated an existing requirement and was removed from the stage output. */
export default function ExistingMatchCard({ match }: { match: ExistingMatch }) {
  return (
    <div
      data-testid="existing-match-card"
      className={`bg-white rounded-lg border border-border border-l-4 ${STATUS_META.existing.border} p-4 space-y-2`}
    >
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-mono text-xs text-muted bg-surface px-2 py-0.5 rounded">
          {match.generated_id}
        </span>
        <StatusBadge status="existing" />
        <span className="text-xs text-muted font-mono">{formatSimilarity(match.similarity)} similar</span>
      </div>
      <h3 className="font-medium text-sm text-ink leading-snug">{match.generated_title}</h3>
      <p className="text-sm text-slate-600 leading-relaxed">{match.generated_description}</p>
      <div className="text-xs border-t border-border pt-2 text-slate-600">
        <span className="font-medium text-ink">Already exists as </span>
        <span className="font-mono text-existing">{match.existing_id}</span>
        {match.existing_title && <span> — {match.existing_title}</span>}
      </div>
    </div>
  )
}
