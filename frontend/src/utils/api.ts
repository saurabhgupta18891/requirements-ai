import type { RunDetail, RunSummary } from '../types'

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
}

export interface StartRunResponse {
  thread_id: string
  status: 'completed' | 'interrupted'
  current_stage?: string
  result?: Record<string, unknown>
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
  }
}

export const startRun = (payload: StartRunPayload) =>
  request<StartRunResponse>('/start', { method: 'POST', body: JSON.stringify(payload) })

export const getConfig = () => request<Config>('/config')

export const listRuns = (limit = 50) => request<RunSummary[]>(`/runs?limit=${limit}`)

export const getRun = (threadId: string) =>
  request<RunDetail>(`/runs/${encodeURIComponent(threadId)}`)
