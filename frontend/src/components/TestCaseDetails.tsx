import type { Requirement } from '../types'

/** Preconditions, numbered steps and the overall expected result of a test case. */
export default function TestCaseDetails({ req }: { req: Requirement }) {
  const steps = req.steps ?? []
  return (
    <div className="text-xs text-slate-600 space-y-2 border-t border-border pt-2 mt-1" data-testid="test-case-details">
      {req.preconditions && (
        <div>
          <span className="font-medium text-ink">Preconditions: </span>
          {req.preconditions}
        </div>
      )}
      {steps.length > 0 && (
        <ol className="list-decimal pl-5 space-y-1" aria-label="Steps">
          {steps.map((step, i) => (
            <li key={i}>
              {step.action}
              {step.expected && <span className="text-muted"> → {step.expected}</span>}
            </li>
          ))}
        </ol>
      )}
      {req.expected_result && (
        <div>
          <span className="font-medium text-ink">Expected: </span>
          {req.expected_result}
        </div>
      )}
    </div>
  )
}
