import GenerateButton from './GenerateButton'

interface Props {
  message: string
  /** When provided, shows a "Generate" call to action. */
  onGenerate?: () => void
  generating?: boolean
}

export default function EmptyState({ message, onGenerate, generating }: Props) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-muted">
      <div className="w-10 h-10 rounded-full border-2 border-dashed border-border flex items-center justify-center mb-3">
        <span className="text-lg">◇</span>
      </div>
      <p className="text-sm">{message}</p>
      {onGenerate && (
        <GenerateButton onClick={onGenerate} loading={generating} className="mt-4">
          Generate
        </GenerateButton>
      )}
    </div>
  )
}
