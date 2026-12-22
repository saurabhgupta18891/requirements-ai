type Priority = 'MUST' | 'SHOULD' | 'COULD' | 'WONT'

const STYLES: Record<Priority, string> = {
  MUST: 'bg-cobalt text-white',
  SHOULD: 'bg-emerald-100 text-emerald-700',
  COULD: 'bg-amber-100 text-amber-700',
  WONT: 'bg-gray-100 text-gray-500',
}

export default function StatusBadge({ priority }: { priority?: string }) {
  if (!priority) return null
  const style = STYLES[priority as Priority] ?? 'bg-surface text-muted'
  return (
    <span className={`font-mono text-xs px-2 py-0.5 rounded font-medium ${style}`}>
      {priority}
    </span>
  )
}
