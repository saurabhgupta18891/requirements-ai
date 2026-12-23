import { useState } from 'react'

interface Props {
  total: number
  decidedCount: number
  selectedCount: number
  allSelected: boolean
  submitting: boolean
  error?: string | null
  onSelectAll: () => void
  onClearSelection: () => void
  onBulkApprove: () => void
  onBulkReject: (reason: string) => void
  onSubmit: () => void
}

/** Select-all, bulk approve/reject and "Submit review" for the stage under review. */
export default function ReviewToolbar({
  total, decidedCount, selectedCount, allSelected, submitting, error,
  onSelectAll, onClearSelection, onBulkApprove, onBulkReject, onSubmit,
}: Props) {
  const [reason, setReason] = useState('')
  const undecided = total - decidedCount

  return (
    <div className="bg-white border border-border rounded-lg p-4 mb-4 space-y-3" data-testid="review-toolbar">
      <div className="flex items-center gap-3 flex-wrap">
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="checkbox" checked={allSelected} onChange={() => (allSelected ? onClearSelection() : onSelectAll())} />
          Select all
        </label>
        <span className="text-xs text-muted">{selectedCount} selected</span>
        <button type="button" disabled={selectedCount === 0} onClick={onBulkApprove}
          className="text-sm px-3 py-1.5 rounded-md border border-approved text-approved hover:bg-emerald-50 disabled:opacity-40 disabled:cursor-not-allowed">
          Approve selected
        </button>
        <input aria-label="Reason for bulk reject" placeholder="Reason to reject selected…" value={reason}
          onChange={e => setReason(e.target.value)}
          className="border border-border rounded-md px-3 py-1.5 text-sm bg-base focus:outline-none focus:border-cobalt min-w-[14rem]" />
        <button type="button" disabled={selectedCount === 0 || !reason.trim()}
          onClick={() => { onBulkReject(reason.trim()); setReason('') }}
          className="text-sm px-3 py-1.5 rounded-md border border-rejected text-rejected hover:bg-red-50 disabled:opacity-40 disabled:cursor-not-allowed">
          Reject selected
        </button>
      </div>

      <div className="flex items-center justify-between gap-4 border-t border-border pt-3">
        <p className="text-xs text-muted">
          {decidedCount} of {total} decided
          {undecided > 0 && ` — the other ${undecided} will be approved when you submit`}
        </p>
        <button type="button" disabled={submitting} onClick={onSubmit}
          className="bg-cobalt text-white text-sm font-medium px-4 py-2 rounded-md hover:bg-cobalt-hover transition-colors disabled:opacity-60 disabled:cursor-not-allowed">
          {submitting ? 'Submitting…' : 'Submit review'}
        </button>
      </div>

      {submitting && <p className="text-xs text-muted">Applying your decisions and generating the next stage — this can take a minute.</p>}
      {error && <p role="alert" className="text-sm text-rejected">{error}</p>}
    </div>
  )
}
