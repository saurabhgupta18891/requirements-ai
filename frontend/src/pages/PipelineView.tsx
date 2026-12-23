import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useRun, isInProgress } from '../hooks/useRun'
import PipelineSidebar, { STAGES } from '../components/PipelineSidebar'
import StagePanel from '../components/StagePanel'
import { EXISTING_KEY_BY_STAGE, type StageKey } from '../types'

export default function PipelineView() {
  const { threadId } = useParams<{ threadId: string }>()
  const [activeStage, setActiveStage] = useState<StageKey>('user_stories')
  const { data: run, isLoading, isError } = useRun(threadId)

  if (isLoading) {
    return <p className="text-sm text-muted py-20 text-center">Loading run…</p>
  }

  if (isError || !run) {
    return (
      <div className="text-center py-20">
        <p className="text-muted text-sm">Run not found.</p>
        <Link to="/" className="text-cobalt text-sm mt-2 inline-block hover:underline">
          ← Back to runs
        </Link>
      </div>
    )
  }

  const counts: Record<StageKey, number> = {
    user_stories: run.user_stories?.length ?? 0,
    tasks: run.tasks?.length ?? 0,
    acceptance_criteria: run.acceptance_criteria?.length ?? 0,
  }
  const existingFor = (key: StageKey) => run.existing_matches?.[EXISTING_KEY_BY_STAGE[key]] ?? []
  const existingCounts: Record<StageKey, number> = {
    user_stories: existingFor('user_stories').length,
    tasks: existingFor('tasks').length,
    acceptance_criteria: existingFor('acceptance_criteria').length,
  }
  const stage = STAGES.find(s => s.key === activeStage) ?? STAGES[0]

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Link to="/" className="text-muted hover:text-ink text-sm transition-colors">
          ← Runs
        </Link>
        <span className="text-border">/</span>
        <h1 className="font-display font-semibold text-xl text-ink">{run.product_name ?? 'Untitled run'}</h1>
        <span
          className={`text-xs px-2 py-0.5 rounded font-medium ml-auto ${
            run.status === 'completed'
              ? 'bg-emerald-100 text-emerald-700'
              : 'bg-amber-100 text-amber-700'
          }`}
        >
          {isInProgress(run.status) ? `${run.status}…` : run.status}
        </span>
      </div>

      <div className="flex gap-8">
        <PipelineSidebar
          counts={counts}
          existingCounts={existingCounts}
          featureRequestCount={run.feature_requests?.length ?? 0}
          active={activeStage}
          onSelect={setActiveStage}
        />
        <StagePanel title={stage.label} items={run[activeStage] ?? []} existing={existingFor(activeStage)} />
      </div>
    </div>
  )
}
