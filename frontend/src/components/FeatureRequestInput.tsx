interface Props {
  value: string
  onChange: (value: string) => void
  showErrors?: boolean
}

/** Number of non-blank lines, i.e. feature requests that will be submitted. */
export function countFeatureRequests(text: string): number {
  return text.split('\n').filter(l => l.trim()).length
}

export default function FeatureRequestInput({ value, onChange, showErrors = false }: Props) {
  const count = countFeatureRequests(value)
  const invalid = showErrors && count === 0

  return (
    <section className="bg-white border border-border rounded-lg p-5 space-y-3">
      <div className="flex items-baseline justify-between">
        <div>
          <label htmlFor="feature_requests" className="font-medium text-sm text-ink">
            Feature Requests *
          </label>
          <p className="text-xs text-muted mt-0.5">One feature request per line</p>
        </div>
        <span className="text-xs text-muted font-mono">{count} {count === 1 ? 'request' : 'requests'}</span>
      </div>
      <textarea
        id="feature_requests"
        required
        rows={6}
        aria-invalid={invalid}
        className={`w-full border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt transition-colors resize-none font-mono ${
          invalid ? 'border-rejected' : 'border-border'
        }`}
        value={value}
        onChange={e => onChange(e.target.value)}
        placeholder={
          'User authentication with email and password\nDashboard with analytics overview\nEmail notifications for key events'
        }
      />
      {invalid && (
        <p role="alert" className="text-xs text-rejected">At least one feature request is required</p>
      )}
    </section>
  )
}
