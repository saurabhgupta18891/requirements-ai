import type { PendingReview, ReviewDecision, RunDetail, RunSummary, StageKey } from '../types'

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8017'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export interface StartRunPayload {
  feature_requests: Array<{ id?: string; level?: string; title: string; description: string }>
  product_context?: {
    product_name: string
    overview?: string
    tech_stack?: string
    primary_users?: string
  }
  model_alias?: string
  hitl_enabled?: boolean
  /** Generate test cases from the acceptance criteria (server default: true). */
  tc_enabled?: boolean
}

export interface StartRunResponse {
  thread_id: string
  status: 'completed' | 'interrupted'
  current_stage?: string
  result?: Record<string, unknown>
  /** Set when status is 'interrupted': the items awaiting review. */
  pending_review?: PendingReview | null
}

export interface Config {
  default_model: string
  allowed_models: string[]
  ia_enabled: boolean
}

export interface StartRunFormValues {
  product_name: string
  overview?: string
  tech_stack?: string
  primary_users?: string
  /** One feature request per line. */
  feature_requests_text: string
  model_alias?: string
  /** Pause for human review after each stage. */
  hitl_enabled?: boolean
  /** Generate test cases after the acceptance criteria; defaults to true. */
  tc_enabled?: boolean
}

/** Build the POST /start payload from the New Run form values. */
export function buildStartRunPayload(form: StartRunFormValues): StartRunPayload {
  const feature_requests = form.feature_requests_text
    .split('\n')
    .map(l => l.trim())
    .filter(Boolean)
    .map((line, i) => ({
      id: `FR-${String(i + 1).padStart(3, '0')}`,
      level: 'feature_request',
      title: line,
      description: line,
    }))

  return {
    feature_requests,
    product_context: {
      product_name: form.product_name,
      overview: form.overview || undefined,
      tech_stack: form.tech_stack || undefined,
      primary_users: form.primary_users || undefined,
    },
    model_alias: form.model_alias || undefined,
    hitl_enabled: form.hitl_enabled ? true : undefined,
    tc_enabled: form.tc_enabled === false ? false : undefined,
  }
}

export const startRun = (payload: StartRunPayload) =>
  request<StartRunResponse>('/start', { method: 'POST', body: JSON.stringify(payload) })

export const getConfig = () => request<Config>('/config')

export const listRuns = (limit = 50) => request<RunSummary[]>(`/runs?limit=${limit}`)

export const getRun = (threadId: string) =>
  request<RunDetail>(`/runs/${encodeURIComponent(threadId)}`)

/** Submit review decisions for a paused run; the backend continues to the next stage. */
export const resumeRun = (threadId: string, decisions: ReviewDecision[], modelAlias?: string) =>
  request<StartRunResponse>('/resume', {
    method: 'POST',
    body: JSON.stringify({ thread_id: threadId, decisions, model_alias: modelAlias }),
  })

/** Readable message from an API error (unwraps FastAPI's {"detail": "..."} body). */
export function describeError(err: unknown): string {
  const raw = err instanceof Error ? err.message : String(err)
  try {
    const detail = (JSON.parse(raw) as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
  } catch {
    /* not JSON */
  }
  return raw || 'Request failed'
}

// ── Export ────────────────────────────────────────────────────────────────────

export type ExportFormat = 'xlsx' | 'markdown' | 'jira_csv' | 'json'

export const EXPORT_FORMATS: Array<{ key: ExportFormat; label: string; hint: string; extension: string }> = [
  { key: 'xlsx', label: 'Excel (.xlsx)', hint: 'One sheet per stage plus a summary', extension: 'xlsx' },
  { key: 'markdown', label: 'Markdown (.md)', hint: 'A readable document for wikis and pull requests', extension: 'md' },
  { key: 'jira_csv', label: 'Jira CSV (.csv)', hint: 'Stories, tasks, sub-tasks and tests for the Jira importer', extension: 'csv' },
  { key: 'json', label: 'JSON (.json)', hint: 'Everything, for scripts and other tools', extension: 'json' },
]

/** File name from a Content-Disposition header, or a fallback. */
export function filenameFromDisposition(header: string | null, fallback: string): string {
  const match = header?.match(/filename="?([^";]+)"?/i)
  return match?.[1] ?? fallback
}

/** Download a run in the given format; `stages` limits what is included. */
export async function exportRun(
  threadId: string,
  format: ExportFormat,
  stages: StageKey[]
): Promise<{ blob: Blob; filename: string }> {
  const query = new URLSearchParams({ format, stages: stages.join(',') })
  const res = await fetch(`${BASE}/runs/${encodeURIComponent(threadId)}/export?${query}`)
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `HTTP ${res.status}`)
  }
  const extension = EXPORT_FORMATS.find(f => f.key === format)?.extension ?? format
  return {
    blob: await res.blob(),
    filename: filenameFromDisposition(res.headers.get('Content-Disposition'), `requirements.${extension}`),
  }
}

/** Hand a blob to the browser as a file download. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
