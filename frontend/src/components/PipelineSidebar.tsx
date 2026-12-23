import type { StageKey } from '../types'

export const STAGES: Array<{ key: StageKey; label: string }> = [
  { key: 'user_stories', label: 'User Stories' },
  { key: 'tasks', label: 'Tasks' },
  { key: 'acceptance_criteria', label: 'Acceptance Criteria' },
  { key: 'test_cases', label: 'Test Cases' },
]

interface Props {
  counts: Record<StageKey, number>
  /** Duplicates dropped per stage; omitted/0 shows nothing. */
  existingCounts?: Partial<Record<StageKey, number>>
  /** Stage currently waiting for human review. */
  pendingStage?: StageKey
  featureRequestCount: number
  active: StageKey
  onSelect: (stage: StageKey) => void
}

export default function PipelineSidebar({ counts, existingCounts = {}, pendingStage, featureRequestCount, active, onSelect }: Props) {
  return (
    <nav aria-label="Pipeline stages" className="w-48 shrink-0 space-y-1">
      <h2 className="text-xs font-medium text-muted uppercase tracking-wide mb-2">Pipeline</h2>
      <div className="flex items-center justify-between px-3 py-2 text-sm text-muted">
        <span>Feature requests</span>
        <span className="font-mono text-xs">{featureRequestCount}</span>
      </div>
      {STAGES.map(stage => {
        const isActive = stage.key === active
        return (
          <button
            key={stage.key}
            type="button"
            onClick={() => onSelect(stage.key)}
            aria-current={isActive ? 'page' : undefined}
            className={`w-full px-3 py-2 rounded-md text-sm text-left transition-colors ${
              isActive ? 'bg-cobalt-light text-cobalt font-medium' : 'text-ink hover:bg-surface'
            }`}
          >
            <span className="flex items-center justify-between gap-2">
              <span>{stage.label}</span>
              <span className="font-mono text-xs opacity-70">{counts[stage.key] || '—'}</span>
            </span>
            {(pendingStage === stage.key || !!existingCounts[stage.key]) && (
              <span className="mt-0.5 flex items-center gap-2 font-mono text-[11px] font-normal">
                {pendingStage === stage.key && <span className="text-pending">needs review</span>}
                {!!existingCounts[stage.key] && (
                  <span title="Generated items that matched existing requirements" className="text-existing">
                    +{existingCounts[stage.key]} existing
                  </span>
                )}
              </span>
            )}
          </button>
        )
      })}
    </nav>
  )
}
