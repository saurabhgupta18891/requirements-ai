import { useEffect, useId, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { EXPORT_FORMATS, describeError, exportRun, saveBlob, type ExportFormat } from '../utils/api'
import { STAGES } from './PipelineSidebar'
import type { RunDetail, StageKey } from '../types'

interface Props {
  run: RunDetail
  onClose: () => void
}

/** Choose a file format and which stages to include, then download the run. */
export default function ExportModal({ run, onClose }: Props) {
  const titleId = useId()
  const countFor = (key: StageKey) => run[key]?.length ?? 0
  const [format, setFormat] = useState<ExportFormat>('xlsx')
  const [stages, setStages] = useState<StageKey[]>(() => STAGES.map(s => s.key).filter(k => countFor(k) > 0))

  const download = useMutation({
    mutationFn: () => exportRun(run.thread_id, format, stages),
    onSuccess: ({ blob, filename }) => {
      saveBlob(blob, filename)
      onClose()
    },
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const toggle = (key: StageKey) =>
    setStages(current => (current.includes(key) ? current.filter(k => k !== key) : [...current, key]))

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4" onMouseDown={e => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-labelledby={titleId}
        className="bg-white rounded-lg border border-border shadow-xl w-full max-w-md max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-4 border-b border-border">
          <h2 id={titleId} className="font-display font-semibold text-base text-ink">Export run</h2>
          <button type="button" aria-label="Close" onClick={onClose} className="text-muted hover:text-ink text-lg leading-none">✕</button>
        </div>

        <div className="p-5 space-y-5">
          <fieldset>
            <legend className="text-xs text-muted mb-2">Format</legend>
            <div className="space-y-2">
              {EXPORT_FORMATS.map(f => (
                <label key={f.key} className="flex items-start gap-2 text-sm text-ink">
                  <input type="radio" name="export-format" className="mt-1" checked={format === f.key} onChange={() => setFormat(f.key)} />
                  <span>
                    {f.label}
                    <span className="block text-xs text-muted">{f.hint}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend className="text-xs text-muted mb-2">Stages</legend>
            <div className="space-y-2">
              {STAGES.map(s => {
                const count = countFor(s.key)
                return (
                  <label key={s.key} className={`flex items-center gap-2 text-sm ${count ? 'text-ink' : 'text-muted'}`}>
                    <input type="checkbox" disabled={count === 0} checked={stages.includes(s.key)} onChange={() => toggle(s.key)} />
                    {s.label}
                    <span className="font-mono text-xs text-muted">{count}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>

          {download.isError && (
            <p role="alert" className="text-sm text-rejected">{describeError(download.error)}</p>
          )}
        </div>

        <div className="flex justify-end gap-3 px-5 py-4 border-t border-border">
          <button type="button" onClick={onClose}
            className="px-4 py-2 text-sm rounded-md border border-border text-ink hover:bg-surface transition-colors">
            Cancel
          </button>
          <button type="button" disabled={stages.length === 0 || download.isPending} onClick={() => download.mutate()}
            className="px-4 py-2 text-sm font-medium rounded-md bg-cobalt text-white hover:bg-cobalt-hover disabled:opacity-50 transition-colors">
            {download.isPending ? 'Exporting…' : 'Export'}
          </button>
        </div>
      </div>
    </div>
  )
}
