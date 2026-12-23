export type RequirementLevel = 'feature_request' | 'user_story' | 'task' | 'acceptance_criteria' | 'test_case'

export type Priority = 'MUST' | 'SHOULD' | 'COULD' | 'WONT'

/** Review / provenance state shown on a requirement card. */
export type ReviewStatus = 'pending' | 'approved' | 'rejected' | 'existing' | 'ai-generated'

export type TestType = 'functional' | 'negative' | 'edge'

/** One step of a test case, with the result expected after it. */
export interface TestStep {
  action: string
  expected: string
}

export interface Requirement {
  id: string
  level: RequirementLevel
  title: string
  description: string
  rationale?: string
  priority?: Priority
  acceptance_criteria?: string
  /** Test cases only (level 'test_case'). */
  test_type?: TestType | null
  preconditions?: string | null
  steps?: TestStep[]
  expected_result?: string | null
  parent_ids: string[]
  source_ids: string[]
  service?: string
  module?: string
  is_existing: boolean
  is_moved: boolean
  /** Set once a reviewer has decided; absent before review. */
  review_status?: 'pending' | 'approved' | 'rejected' | null
  /** The reviewer's comment / rejection reason. */
  review_comment?: string | null
}

export type StageKey = 'user_stories' | 'tasks' | 'acceptance_criteria' | 'test_cases'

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

export type ExistingMatchKey =
  | 'user_stories_existing' | 'tasks_existing' | 'acceptance_criteria_existing' | 'test_cases_existing'

/** Dedup matches per stage; a stage is absent when nothing matched. */
export type ExistingMatches = Partial<Record<ExistingMatchKey, ExistingMatch[]>>

/** Which existing-matches list belongs to which stage. */
export const EXISTING_KEY_BY_STAGE: Record<StageKey, ExistingMatchKey> = {
  user_stories: 'user_stories_existing',
  tasks: 'tasks_existing',
  acceptance_criteria: 'acceptance_criteria_existing',
  test_cases: 'test_cases_existing',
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
  /** Absent on runs saved before test case generation existed. */
  tc_count?: number
  duration_ms: number | null
}

/** Full run returned by GET /runs/{thread_id}. */
export interface RunDetail extends RunSummary {
  feature_requests: Requirement[]
  user_stories: Requirement[]
  tasks: Requirement[]
  acceptance_criteria: Requirement[]
  /** Absent when the run was started without test case generation. */
  test_cases?: Requirement[]
  /** Absent on runs saved before dedup matches were persisted. */
  existing_matches?: ExistingMatches
  /** Items a reviewer rejected, per stage; absent on runs without review. */
  rejected_requirements?: Partial<Record<StageKey, Requirement[]>>
  /** Set while the run is paused waiting for review. */
  pending_review?: PendingReview | null
}

// ── Human review (HITL) ─────────────────────────────────────────────────────

export type ReviewAction = 'approve' | 'reject' | 'edit'

/** Fields a reviewer may change on an item. */
export type EditableField =
  | 'title' | 'description' | 'rationale' | 'priority' | 'acceptance_criteria' | 'service' | 'module'
  | 'test_type' | 'preconditions' | 'steps' | 'expected_result'

export interface ReviewDecision {
  id: string
  action: ReviewAction
  /** Required when rejecting; optional comment otherwise. */
  reason?: string
  /** Only for action 'edit'. */
  edits?: Partial<Pick<Requirement, EditableField>>
}

/** What a paused run is waiting on: the items of the stage that just finished generating. */
export interface PendingReview {
  stage: string
  /** The run-result key holding the stage's items, e.g. 'user_stories'. */
  state_key: StageKey
  items: Requirement[]
}
