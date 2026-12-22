import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { startRun, getConfig } from '../utils/api'
import { saveRun } from '../utils/storage'
import type { Requirement } from '../types'

export default function NewRun() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [models, setModels] = useState<string[]>([])

  const [form, setForm] = useState({
    product_name: '',
    overview: '',
    tech_stack: '',
    primary_users: '',
    feature_requests_text: '',
    model_alias: '',
  })

  useEffect(() => {
    getConfig()
      .then(c => setModels(c.allowed_models ?? []))
      .catch(() => {/* backend not running yet — silent */})
  }, [])

  const set = (key: keyof typeof form) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => setForm(f => ({ ...f, [key]: e.target.value }))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setLoading(true)

    const lines = form.feature_requests_text
      .split('\n')
      .map(l => l.trim())
      .filter(Boolean)

    const feature_requests = lines.map((line, i) => ({
      id: `FR-${String(i + 1).padStart(3, '0')}`,
      level: 'feature_request',
      title: line,
      description: line,
    }))

    try {
      const res = await startRun({
        feature_requests,
        product_context: {
          product_name: form.product_name,
          overview: form.overview || undefined,
          tech_stack: form.tech_stack || undefined,
          primary_users: form.primary_users || undefined,
        },
        model_alias: form.model_alias || undefined,
      })

      saveRun({
        thread_id: res.thread_id,
        product_name: form.product_name,
        created_at: new Date().toISOString(),
        status: res.status,
        result: res.result as {
          user_stories?: Requirement[]
          tasks?: Requirement[]
          acceptance_criteria?: Requirement[]
        },
      })

      navigate(`/run/${res.thread_id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Request failed')
    } finally {
      setLoading(false)
    }
  }

  const inputCls =
    'w-full border border-border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt transition-colors'

  return (
    <div className="max-w-2xl">
      <h1 className="font-display font-semibold text-2xl text-ink mb-6">New Run</h1>

      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Product Context */}
        <section className="bg-white border border-border rounded-lg p-5 space-y-4">
          <h2 className="font-medium text-sm text-ink">Product Context</h2>

          <div>
            <label className="block text-xs text-muted mb-1">Product Name *</label>
            <input
              required
              className={inputCls}
              value={form.product_name}
              onChange={set('product_name')}
              placeholder="e.g. TaskFlow SaaS"
            />
          </div>

          <div>
            <label className="block text-xs text-muted mb-1">Overview</label>
            <textarea
              rows={2}
              className={`${inputCls} resize-none`}
              value={form.overview}
              onChange={set('overview')}
              placeholder="One sentence describing what the product does"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-muted mb-1">Tech Stack</label>
              <input
                className={inputCls}
                value={form.tech_stack}
                onChange={set('tech_stack')}
                placeholder="React, Node.js, PostgreSQL"
              />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Primary Users</label>
              <input
                className={inputCls}
                value={form.primary_users}
                onChange={set('primary_users')}
                placeholder="SaaS product managers"
              />
            </div>
          </div>
        </section>

        {/* Feature Requests */}
        <section className="bg-white border border-border rounded-lg p-5 space-y-3">
          <div>
            <h2 className="font-medium text-sm text-ink">Feature Requests *</h2>
            <p className="text-xs text-muted mt-0.5">One feature request per line</p>
          </div>
          <textarea
            required
            rows={6}
            className={`${inputCls} resize-none font-mono`}
            value={form.feature_requests_text}
            onChange={set('feature_requests_text')}
            placeholder={
              'User authentication with email and password\nDashboard with analytics overview\nEmail notifications for key events'
            }
          />
        </section>

        {/* Options */}
        {models.length > 0 && (
          <section className="bg-white border border-border rounded-lg p-5">
            <h2 className="font-medium text-sm text-ink mb-3">Options</h2>
            <div>
              <label className="block text-xs text-muted mb-1">Model</label>
              <select
                className="border border-border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt"
                value={form.model_alias}
                onChange={set('model_alias')}
              >
                <option value="">Default</option>
                {models.map(m => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
          </section>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-md px-4 py-3">
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full bg-cobalt text-white font-medium py-3 rounded-md hover:bg-cobalt-hover transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {loading ? 'Generating requirements…' : 'Generate Requirements'}
        </button>
      </form>
    </div>
  )
}
