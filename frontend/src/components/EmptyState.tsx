export default function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-muted">
      <div className="w-10 h-10 rounded-full border-2 border-dashed border-border flex items-center justify-center mb-3">
        <span className="text-lg">◇</span>
      </div>
      <p className="text-sm">{message}</p>
    </div>
  )
}
