import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useRun, isInProgress } from '../hooks/useRun'
import { useReview, useSubmitReview } from '../hooks/useReview'
import PipelineSidebar, { STAGES } from '../components/PipelineSidebar'
import StagePanel from '../components/StagePanel'
import ReviewModal from '../components/ReviewModal'
import ReviewToolbar from '../components/ReviewToolbar'
import ExportModal from '../components/ExportModal'
import type { ReviewControls } from '../components/RequirementCard'
import { describeError } from '../utils/api'
import { runStatusLabel } from '../utils/status'
import { EXISTING_KEY_BY_STAGE, type ExistingMatch, type PendingReview, type Requirement, type StageKey } from '../types'

interface ReviewableStageProps {
  threadId: string
  title: string
  pending: PendingReview
  existing: ExistingMatch[]
  rejected: Requirement[]
}

/** The stage that is paused for review: cards with approve / review controls plus the submit toolbar. */
function ReviewableStage({ threadId, title, pending, existing, rejected }: ReviewableStageProps) {
  const review = useReview(pending.items)
  const submit = useSubmitReview(threadId)
  const [openId, setOpenId] = useState<string | null>(null)
  const openItem = pending.items.find(i => i.id === openId)

  const getReview = (req: Requirement): ReviewControls => ({
    decision: review.byId[req.id],
    selected: review.selected.includes(req.id),
    onToggleSelect: () => review.toggleSelect(req.id),
    onApprove: () => review.approve(req.id),
    onOpen: () => setOpenId(req.id),
    onUndo: () => review.clear(req.id),
  })

  return (
    <div className="flex-1 min-w-0">
      <div role="status" className="bg-amber-50 border border-amber-200 text-pending text-sm rounded-md px-4 py-3 mb-4">
        <span className="font-medium">Review required:</span> check the {pending.items.length} generated {title.toLowerCase()} below.
        Approved and edited items move on to the next stage; rejected items are held back.
      </div>

      <ReviewToolbar
        total={pending.items.length}
        decidedCount={review.decidedCount}
        selectedCount={review.selected.length}
        allSelected={review.allSelected}
        submitting={submit.isPending}
        error={submit.isError ? describeError(submit.error) : null}
        onSelectAll={review.selectAll}
        onClearSelection={review.clearSelection}
        onBulkApprove={review.bulkApprove}
        onBulkReject={review.bulkReject}
        onSubmit={() => submit.mutate(review.decisions)}
      />

      <StagePanel title={title} items={pending.items} existing={existing} rejected={rejected} getReview={getReview} />

      {openItem && (
        <ReviewModal
          key={openItem.id}
          item={openItem}
          initial={review.byId[openItem.id]}
          onClose={() => setOpenId(null)}
          onSubmit={decision => {
            if (decision.action === 'approve') review.approve(decision.id)
            else if (decision.action === 'reject') review.reject(decision.id, decision.reason ?? '')
            else review.edit(decision.id, decision.edits ?? {}, decision.reason)
            setOpenId(null)
          }}
        />
      )}
    </div>
  )
}

export default function PipelineView() {
  const { threadId } = useParams<{ threadId: string }>()
  const [selectedStage, setSelectedStage] = useState<StageKey | null>(null)
  const [exporting, setExporting] = useState(false)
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

  const pending = run.status === 'interrupted' ? run.pending_review ?? null : null
  const pendingStage = pending?.state_key
  // Land on the stage that needs review; the user can still browse other stages.
  const activeStage: StageKey = selectedStage ?? pendingStage ?? 'user_stories'

  const counts: Record<StageKey, number> = {
    user_stories: run.user_stories?.length ?? 0,
    tasks: run.tasks?.length ?? 0,
    acceptance_criteria: run.acceptance_criteria?.length ?? 0,
    test_cases: run.test_cases?.length ?? 0,
  }
  const existingFor = (key: StageKey) => run.existing_matches?.[EXISTING_KEY_BY_STAGE[key]] ?? []
  const rejectedFor = (key: StageKey) => run.rejected_requirements?.[key] ?? []
  const existingCounts: Record<StageKey, number> = {
    user_stories: existingFor('user_stories').length,
    tasks: existingFor('tasks').length,
    acceptance_criteria: existingFor('acceptance_criteria').length,
    test_cases: existingFor('test_cases').length,
  }
  // How many test cases verify each acceptance criterion (shown on the criteria cards).
  const testCountsByCriterion: Record<string, number> = {}
  for (const tc of run.test_cases ?? []) {
    for (const parent of tc.parent_ids) testCountsByCriterion[parent] = (testCountsByCriterion[parent] ?? 0) + 1
  }
  const stage = STAGES.find(s => s.key === activeStage) ?? STAGES[0]
  const reviewingThisStage = !!pending && pending.state_key === activeStage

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
          {isInProgress(run.status) ? `${run.status}…` : runStatusLabel(run.status)}
        </span>
        {STAGES.some(s => (run[s.key]?.length ?? 0) > 0) && (
          <button type="button" onClick={() => setExporting(true)}
            className="text-sm px-3 py-1.5 rounded-md border border-border text-ink hover:bg-surface transition-colors">
            Export
          </button>
        )}
      </div>

      <div className="flex gap-8">
        <PipelineSidebar
          counts={counts}
          existingCounts={existingCounts}
          pendingStage={pendingStage}
          featureRequestCount={run.feature_requests?.length ?? 0}
          active={activeStage}
          onSelect={setSelectedStage}
        />
        {reviewingThisStage && pending ? (
          <ReviewableStage
            key={`${threadId}-${pending.stage}`}
            threadId={run.thread_id}
            title={stage.label}
            pending={pending}
            existing={existingFor(activeStage)}
            rejected={rejectedFor(activeStage)}
          />
        ) : (
          <StagePanel
            title={stage.label}
            items={run[activeStage] ?? []}
            existing={existingFor(activeStage)}
            rejected={rejectedFor(activeStage)}
            testCounts={activeStage === 'acceptance_criteria' ? testCountsByCriterion : undefined}
          />
        )}
      </div>
      {exporting && <ExportModal run={run} onClose={() => setExporting(false)} />}
    </div>
  )
}
