export type RequirementLevel = 'feature_request' | 'user_story' | 'task' | 'acceptance_criteria'

export type Priority = 'MUST' | 'SHOULD' | 'COULD' | 'WONT'

/** Review / provenance state shown on a requirement card. */
export type ReviewStatus = 'pending' | 'approved' | 'rejected' | 'existing' | 'ai-generated'

export interface Requirement {
  id: string
  level: RequirementLevel
  title: string
  description: string
  rationale?: string
  priority?: Priority
  acceptance_criteria?: string
  parent_ids: string[]
  source_ids: string[]
  service?: string
  module?: string
  is_existing: boolean
  is_moved: boolean
  /** Set once HITL review (Phase 4) records a decision. */
  review_status?: 'pending' | 'approved' | 'rejected'
}

export type StageKey = 'user_stories' | 'tasks' | 'acceptance_criteria'

/** Row returned by GET /runs (no payloads). */
export interface RunSummary {
  thread_id: string
  created_at: string | null
  status: string
  product_name: string | null
  model_alias: string | null
  stories_count: number
  tasks_count: number
  ac_count: number
  duration_ms: number | null
}

/** Full run returned by GET /runs/{thread_id}. */
export interface RunDetail extends RunSummary {
  feature_requests: Requirement[]
  user_stories: Requirement[]
  tasks: Requirement[]
  acceptance_criteria: Requirement[]
}
