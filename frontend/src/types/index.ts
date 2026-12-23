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

/** A generated item that dedup matched to an existing requirement and dropped from the stage output. */
export interface ExistingMatch {
  level: RequirementLevel
  generated_id: string
  generated_title: string
  generated_description: string
  existing_id: string
  existing_title?: string | null
  /** Cosine similarity, 0–1. */
  similarity: number
}

export type ExistingMatchKey = 'user_stories_existing' | 'tasks_existing' | 'acceptance_criteria_existing'

/** Dedup matches per stage; a stage is absent when nothing matched. */
export type ExistingMatches = Partial<Record<ExistingMatchKey, ExistingMatch[]>>

/** Which existing-matches list belongs to which stage. */
export const EXISTING_KEY_BY_STAGE: Record<StageKey, ExistingMatchKey> = {
  user_stories: 'user_stories_existing',
  tasks: 'tasks_existing',
  acceptance_criteria: 'acceptance_criteria_existing',
}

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
  /** Absent on runs saved before dedup matches were persisted. */
  existing_matches?: ExistingMatches
}
