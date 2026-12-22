import type { RunRecord } from '../types'

const KEY = 'requirements_ai_runs'

export function getRuns(): RunRecord[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '[]') as RunRecord[]
  } catch {
    return []
  }
}

export function getRun(threadId: string): RunRecord | null {
  return getRuns().find(r => r.thread_id === threadId) ?? null
}

export function saveRun(run: RunRecord): void {
  const existing = getRuns().filter(r => r.thread_id !== run.thread_id)
  localStorage.setItem(KEY, JSON.stringify([run, ...existing].slice(0, 50)))
}
