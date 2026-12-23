import type { ReactNode } from 'react'

interface Props {
  onClick?: () => void
  loading?: boolean
  disabled?: boolean
  /** Use 'submit' inside a form. */
  type?: 'button' | 'submit'
  children?: ReactNode
  loadingLabel?: string
  className?: string
}

/** Primary CTA. Disabled and relabelled while a generation is in flight. */
export default function GenerateButton({
  onClick,
  loading = false,
  disabled = false,
  type = 'button',
  children = 'Generate',
  loadingLabel = 'Generating…',
  className = '',
}: Props) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={loading || disabled}
      aria-busy={loading}
      className={`bg-cobalt text-white font-medium text-sm px-4 py-2 rounded-md hover:bg-cobalt-hover transition-colors disabled:opacity-60 disabled:cursor-not-allowed ${className}`}
    >
      {loading ? loadingLabel : children}
    </button>
  )
}
