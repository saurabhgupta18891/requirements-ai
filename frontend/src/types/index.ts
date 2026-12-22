export interface Requirement {
  id: string
  level: 'feature_request' | 'user_story' | 'task' | 'acceptance_criteria'
  title: string
  description: string
  rationale?: string
  priority?: 'MUST' | 'SHOULD' | 'COULD' | 'WONT'
  acceptance_criteria?: string
  parent_ids: string[]
  source_ids: string[]
  service?: string
  module?: string
  is_existing: boolean
  is_moved: boolean
}

export interface RunResult {
  user_stories?: Requirement[]
  tasks?: Requirement[]
  acceptance_criteria?: Requirement[]
}

export interface RunRecord {
  thread_id: string
  product_name: string
  created_at: string
  status: string
  result?: RunResult
}
