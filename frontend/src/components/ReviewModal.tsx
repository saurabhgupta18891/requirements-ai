import { useEffect, useId, useState } from 'react'
import type { EditableField, Priority, Requirement, ReviewDecision } from '../types'

const PRIORITIES: Priority[] = ['MUST', 'SHOULD', 'COULD', 'WONT']

interface Props {
  item: Requirement
  /** Existing decision, to pre-fill the form when re-opening. */
  initial?: ReviewDecision
  onSubmit: (decision: ReviewDecision) => void
  onClose: () => void
}

interface FormValues {
  title: string
  description: string
  acceptance_criteria: string
  priority: string
  service: string
}

function initialValues(item: Requirement, initial?: ReviewDecision): FormValues {
  const base: FormValues = {
    title: item.title,
    description: item.description,
    acceptance_criteria: item.acceptance_criteria ?? '',
    priority: item.priority ?? '',
    service: item.service ?? '',
  }
  if (initial?.action !== 'edit' || !initial.edits) return base
  return { ...base, ...(initial.edits as Partial<FormValues>) }
}

/** Fields whose value differs from the item. */
export function computeEdits(item: Requirement, values: FormValues): Partial<Pick<Requirement, EditableField>> {
  const edits: Record<string, string> = {}
  for (const field of Object.keys(values) as Array<keyof FormValues>) {
    const original = (item[field] as string | undefined) ?? ''
    if (values[field].trim() !== original.trim()) edits[field] = values[field].trim()
  }
  return edits as Partial<Pick<Requirement, EditableField>>
}

const fieldCls =
  'w-full border border-border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt transition-colors'

export default function ReviewModal({ item, initial, onSubmit, onClose }: Props) {
  const [values, setValues] = useState<FormValues>(() => initialValues(item, initial))
  const [comment, setComment] = useState(initial?.reason ?? '')
  const [commentError, setCommentError] = useState(false)
  const titleId = useId()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const edits = computeEdits(item, values)
  const changed = Object.keys(edits).length > 0
  const set = (key: keyof FormValues) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => setValues(v => ({ ...v, [key]: e.target.value }))

  const reject = () => {
    if (!comment.trim()) {
      setCommentError(true)
      return
    }
    onSubmit({ id: item.id, action: 'reject', reason: comment.trim() })
  }

  const approve = () => {
    const reason = comment.trim() || undefined
    onSubmit(
      changed
        ? { id: item.id, action: 'edit', edits, ...(reason ? { reason } : {}) }
        : { id: item.id, action: 'approve', ...(reason ? { reason } : {}) }
    )
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4" onMouseDown={e => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-labelledby={titleId}
        className="bg-white rounded-lg border border-border shadow-xl w-full max-w-xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-4 border-b border-border">
          <h2 id={titleId} className="font-display font-semibold text-base text-ink">Review {item.id}</h2>
          <button type="button" aria-label="Close" onClick={onClose} className="text-muted hover:text-ink text-lg leading-none">✕</button>
        </div>

        <div className="p-5 space-y-4">
          <div>
            <label htmlFor="rv-title" className="block text-xs text-muted mb-1">Title</label>
            <input id="rv-title" className={fieldCls} value={values.title} onChange={set('title')} />
          </div>
          <div>
            <label htmlFor="rv-description" className="block text-xs text-muted mb-1">Description</label>
            <textarea id="rv-description" rows={3} className={`${fieldCls} resize-none`} value={values.description} onChange={set('description')} />
          </div>
          <div>
            <label htmlFor="rv-ac" className="block text-xs text-muted mb-1">Acceptance criteria</label>
            <textarea id="rv-ac" rows={3} className={`${fieldCls} resize-none`} value={values.acceptance_criteria} onChange={set('acceptance_criteria')} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label htmlFor="rv-priority" className="block text-xs text-muted mb-1">Priority</label>
              <select id="rv-priority" className={fieldCls} value={values.priority} onChange={set('priority')}>
                <option value="">—</option>
                {PRIORITIES.map(p => <option key={p} value={p}>{p}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="rv-service" className="block text-xs text-muted mb-1">Service</label>
              <input id="rv-service" className={fieldCls} value={values.service} onChange={set('service')} />
            </div>
          </div>
          <div>
            <label htmlFor="rv-comment" className="block text-xs text-muted mb-1">Comment (required when rejecting)</label>
            <textarea id="rv-comment" rows={2} aria-invalid={commentError}
              className={`${fieldCls} resize-none ${commentError ? 'border-rejected' : ''}`}
              value={comment} onChange={e => { setComment(e.target.value); setCommentError(false) }} />
            {commentError && (
              <p role="alert" className="text-xs text-rejected mt-1">A comment is required to reject</p>
            )}
          </div>
        </div>

        <div className="flex justify-end gap-3 px-5 py-4 border-t border-border">
          <button type="button" onClick={reject}
            className="px-4 py-2 text-sm font-medium rounded-md border border-rejected text-rejected hover:bg-red-50 transition-colors">
            Reject
          </button>
          <button type="button" onClick={approve}
            className="px-4 py-2 text-sm font-medium rounded-md bg-cobalt text-white hover:bg-cobalt-hover transition-colors">
            {changed ? 'Approve with changes →' : 'Approve'}
          </button>
        </div>
      </div>
    </div>
  )
}
