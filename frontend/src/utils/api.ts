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

export const startRun = (payload: StartRunPayload) =>
  request<StartRunResponse>('/start', { method: 'POST', body: JSON.stringify(payload) })

export const getConfig = () => request<Config>('/config')
