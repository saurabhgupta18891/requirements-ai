import { useQuery } from '@tanstack/react-query'
import { getRun } from '../utils/api'

/**
 * Statuses that mean the pipeline is still generating, so we keep polling.
 * 'interrupted' is deliberately excluded: the run is paused waiting for a human review
 * (Phase 4), not working, so polling would only waste requests.
 */
export const IN_PROGRESS_STATUSES = ['running', 'pending']

export const POLL_INTERVAL_MS = 2000

export function isInProgress(status: string | undefined): boolean {
  return status !== undefined && IN_PROGRESS_STATUSES.includes(status)
}

/** Fetch one run; keeps polling while the run is still generating. */
export function useRun(threadId: string | undefined) {
  return useQuery({
    queryKey: ['run', threadId],
    queryFn: () => getRun(threadId as string),
    enabled: !!threadId,
    refetchInterval: query => (isInProgress(query.state.data?.status) ? POLL_INTERVAL_MS : false),
  })
}
