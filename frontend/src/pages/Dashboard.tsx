import { Link } from 'react-router-dom'
import { useRuns } from '../hooks/useRuns'
import EmptyState from '../components/EmptyState'
import { runStatusLabel } from '../utils/status'

export default function Dashboard() {
  const { data: runs, isLoading, isError, error } = useRuns()

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="font-display font-semibold text-2xl text-ink">Runs</h1>
        <Link
          to="/new"
          className="bg-cobalt text-white text-sm font-medium px-4 py-2 rounded-md hover:bg-cobalt-hover transition-colors"
        >
          New Run
        </Link>
      </div>

      {isLoading ? (
        <p className="text-sm text-muted py-10 text-center">Loading runs…</p>
      ) : isError ? (
        <div role="alert" className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-md px-4 py-3">
          Could not load runs: {error instanceof Error ? error.message : 'request failed'}. Is the backend running?
        </div>
      ) : !runs || runs.length === 0 ? (
        <EmptyState message="No runs yet — create your first run to get started" />
      ) : (
        <div className="space-y-3">
          {runs.map(run => (
            <Link
              key={run.thread_id}
              to={`/run/${run.thread_id}`}
              className="block bg-white border border-border rounded-lg p-4 hover:border-cobalt transition-colors group"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="font-medium text-ink group-hover:text-cobalt transition-colors">
                    {run.product_name ?? 'Untitled run'}
                  </span>
                  <span className="text-xs text-muted font-mono">{run.thread_id.slice(0, 8)}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span
                    className={`text-xs px-2 py-0.5 rounded font-medium ${
                      run.status === 'completed'
                        ? 'bg-emerald-100 text-emerald-700'
                        : 'bg-amber-100 text-amber-700'
                    }`}
                  >
                    {runStatusLabel(run.status)}
                  </span>
                  {run.created_at && (
                    <span className="text-xs text-muted">
                      {new Date(run.created_at).toLocaleDateString()}
                    </span>
                  )}
                </div>
              </div>
              <div className="mt-2 flex gap-5 text-xs text-muted">
                <span>{run.stories_count} stories</span>
                <span>{run.tasks_count} tasks</span>
                <span>{run.ac_count} AC items</span>
                {!!run.tc_count && <span>{run.tc_count} test cases</span>}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
