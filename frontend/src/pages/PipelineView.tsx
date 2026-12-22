import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { getRun } from '../utils/storage'
import RequirementCard from '../components/RequirementCard'
import EmptyState from '../components/EmptyState'
import type { Requirement } from '../types'

const TABS = [
  { key: 'user_stories' as const, label: 'User Stories' },
  { key: 'tasks' as const, label: 'Tasks' },
  { key: 'acceptance_criteria' as const, label: 'Acceptance Criteria' },
]

export default function PipelineView() {
  const { threadId } = useParams<{ threadId: string }>()
  const [activeTab, setActiveTab] = useState<'user_stories' | 'tasks' | 'acceptance_criteria'>(
    'user_stories'
  )

  const run = threadId ? getRun(threadId) : null

  if (!run) {
    return (
      <div className="text-center py-20">
        <p className="text-muted text-sm">Run not found.</p>
        <Link to="/" className="text-cobalt text-sm mt-2 inline-block hover:underline">
          ← Back to runs
        </Link>
      </div>
    )
  }

  const items: Requirement[] = (run.result?.[activeTab] as Requirement[] | undefined) ?? []

  return (
    <div>
      {/* Breadcrumb + header */}
      <div className="flex items-center gap-3 mb-6">
        <Link to="/" className="text-muted hover:text-ink text-sm transition-colors">
          ← Runs
        </Link>
        <span className="text-border">/</span>
        <h1 className="font-display font-semibold text-xl text-ink">{run.product_name}</h1>
        <span
          className={`text-xs px-2 py-0.5 rounded font-medium ml-auto ${
            run.status === 'completed'
              ? 'bg-emerald-100 text-emerald-700'
              : 'bg-amber-100 text-amber-700'
          }`}
        >
          {run.status}
        </span>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-3 gap-3 mb-6">
        {TABS.map(tab => (
          <div key={tab.key} className="bg-white border border-border rounded-lg p-3 text-center">
            <div className="font-display font-semibold text-2xl text-ink">
              {run.result?.[tab.key]?.length ?? 0}
            </div>
            <div className="text-xs text-muted mt-0.5">{tab.label}</div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex border-b border-border mb-5">
        {TABS.map(tab => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px ${
              activeTab === tab.key
                ? 'border-cobalt text-cobalt'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            {tab.label}
            <span className="ml-1.5 text-xs font-mono opacity-60">
              {run.result?.[tab.key]?.length ?? 0}
            </span>
          </button>
        ))}
      </div>

      {/* Items */}
      {items.length === 0 ? (
        <EmptyState message={`No ${tab(activeTab)} generated`} />
      ) : (
        <div className="space-y-3">
          {items.map(req => (
            <RequirementCard key={req.id} req={req} />
          ))}
        </div>
      )}
    </div>
  )
}

function tab(key: string) {
  return key.replace(/_/g, ' ')
}
