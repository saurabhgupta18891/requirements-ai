import { useEffect, useId, useState } from 'react'
import type { EditableField, Priority, Requirement, ReviewDecision, TestStep, TestType } from '../types'

const PRIORITIES: Priority[] = ['MUST', 'SHOULD', 'COULD', 'WONT']
const TEST_TYPES: TestType[] = ['functional', 'negative', 'edge']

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
  // Test cases only: present in the form values only for items of level 'test_case'.
  test_type?: string
  preconditions?: string
  expected_result?: string
  steps?: TestStep[]
}

function initialValues(item: Requirement, initial?: ReviewDecision): FormValues {
  const base: FormValues = {
    title: item.title,
    description: item.description,
    acceptance_criteria: item.acceptance_criteria ?? '',
    priority: item.priority ?? '',
    service: item.service ?? '',
  }
  if (item.level === 'test_case') {
    base.test_type = item.test_type ?? ''
    base.preconditions = item.preconditions ?? ''
    base.expected_result = item.expected_result ?? ''
    base.steps = (item.steps ?? []).map(s => ({ ...s }))
  }
  if (initial?.action !== 'edit' || !initial.edits) return base
  return { ...base, ...(initial.edits as Partial<FormValues>) }
}

/** Steps without an action are dropped; text is trimmed. */
function cleanSteps(steps: TestStep[]): TestStep[] {
  return steps
    .map(s => ({ action: s.action.trim(), expected: (s.expected ?? '').trim() }))
    .filter(s => s.action)
}

const sameSteps = (a: TestStep[], b: TestStep[]) => JSON.stringify(a) === JSON.stringify(b)

/** Fields whose value differs from the item. */
export function computeEdits(item: Requirement, values: FormValues): Partial<Pick<Requirement, EditableField>> {
  const edits: Record<string, unknown> = {}
  for (const field of Object.keys(values) as Array<keyof FormValues>) {
    if (field === 'steps') {
      const steps = cleanSteps(values.steps ?? [])
      if (!sameSteps(steps, cleanSteps(item.steps ?? []))) edits.steps = steps
      continue
    }
    const value = (values[field] as string | undefined) ?? ''
    const original = (item[field] as string | null | undefined) ?? ''
    if (value.trim() !== original.trim()) edits[field] = value.trim()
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
  const isTestCase = item.level === 'test_case'
  const steps = values.steps ?? []
  const setSteps = (next: TestStep[]) => setValues(v => ({ ...v, steps: next }))
  const setStep = (i: number, patch: Partial<TestStep>) =>
    setSteps(steps.map((s, idx) => (idx === i ? { ...s, ...patch } : s)))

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
          {isTestCase ? (
            <>
              <div>
                <label htmlFor="rv-type" className="block text-xs text-muted mb-1">Test type</label>
                <select id="rv-type" className={fieldCls} value={values.test_type ?? ''} onChange={set('test_type')}>
                  <option value="">—</option>
                  {TEST_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="rv-pre" className="block text-xs text-muted mb-1">Preconditions</label>
                <textarea id="rv-pre" rows={2} className={`${fieldCls} resize-none`} value={values.preconditions ?? ''} onChange={set('preconditions')} />
              </div>
              <fieldset>
                <legend className="block text-xs text-muted mb-1">Steps</legend>
                <div className="space-y-2">
                  {steps.map((step, i) => (
                    <div key={i} className="flex gap-2 items-start">
                      <span className="font-mono text-xs text-muted pt-2 w-5">{i + 1}.</span>
                      <input aria-label={`Step ${i + 1} action`} placeholder="Action" className={fieldCls}
                        value={step.action} onChange={e => setStep(i, { action: e.target.value })} />
                      <input aria-label={`Step ${i + 1} expected`} placeholder="Expected result" className={fieldCls}
                        value={step.expected} onChange={e => setStep(i, { expected: e.target.value })} />
                      <button type="button" aria-label={`Remove step ${i + 1}`} onClick={() => setSteps(steps.filter((_, idx) => idx !== i))}
                        className="text-muted hover:text-rejected text-lg leading-none pt-1">✕</button>
                    </div>
                  ))}
                </div>
                <button type="button" onClick={() => setSteps([...steps, { action: '', expected: '' }])}
                  className="mt-2 text-xs text-cobalt hover:underline">+ Add step</button>
              </fieldset>
              <div>
                <label htmlFor="rv-expected" className="block text-xs text-muted mb-1">Expected result</label>
                <textarea id="rv-expected" rows={2} className={`${fieldCls} resize-none`} value={values.expected_result ?? ''} onChange={set('expected_result')} />
              </div>
            </>
          ) : (
          <div>
            <label htmlFor="rv-ac" className="block text-xs text-muted mb-1">Acceptance criteria</label>
            <textarea id="rv-ac" rows={3} className={`${fieldCls} resize-none`} value={values.acceptance_criteria} onChange={set('acceptance_criteria')} />
          </div>
          )}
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
