import { useQuery } from '@tanstack/react-query'
import { listRuns } from '../utils/api'

export function useRuns() {
  return useQuery({ queryKey: ['runs'], queryFn: () => listRuns() })
}
