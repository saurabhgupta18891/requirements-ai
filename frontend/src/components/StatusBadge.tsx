import type { ReviewStatus } from '../types'

export const STATUS_META: Record<ReviewStatus, { label: string; badge: string; border: string }> = {
  pending: { label: 'pending', badge: 'bg-amber-50 text-pending', border: 'border-l-pending' },
  approved: { label: 'approved', badge: 'bg-emerald-50 text-approved', border: 'border-l-approved' },
  rejected: { label: 'rejected', badge: 'bg-red-50 text-rejected', border: 'border-l-rejected' },
  existing: { label: 'existing', badge: 'bg-purple-50 text-existing', border: 'border-l-existing' },
  'ai-generated': { label: 'AI-generated', badge: 'bg-cobalt-light text-cobalt', border: 'border-l-cobalt' },
}

export default function StatusBadge({ status }: { status: ReviewStatus }) {
  const meta = STATUS_META[status]
  return (
    <span
      data-status={status}
      className={`font-mono text-[11px] px-2 py-0.5 rounded font-medium ${meta.badge}`}
    >
      {meta.label}
    </span>
  )
}
