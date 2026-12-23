import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { buildStartRunPayload, describeError, getConfig, isLimitReached, startRun } from '../utils/api'
import { UpgradeActions } from '../components/UsageBanner'
import ProductContextForm, {
  EMPTY_PRODUCT_CONTEXT,
  validateProductContext,
  type ProductContextValues,
} from '../components/ProductContextForm'
import FeatureRequestInput, { countFeatureRequests } from '../components/FeatureRequestInput'
import GenerateButton from '../components/GenerateButton'

export default function NewRun() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [context, setContext] = useState<ProductContextValues>(EMPTY_PRODUCT_CONTEXT)
  const [featureText, setFeatureText] = useState('')
  const [modelAlias, setModelAlias] = useState('')
  const [hitl, setHitl] = useState(false)
  const [testCases, setTestCases] = useState(true)
  const [showErrors, setShowErrors] = useState(false)

  // Backend may not be running yet — the model list is optional.
  const { data: config } = useQuery({ queryKey: ['config'], queryFn: getConfig, retry: false })
  const models = config?.allowed_models ?? []

  const mutation = useMutation({
    mutationFn: startRun,
    onSuccess: res => {
      queryClient.invalidateQueries({ queryKey: ['runs'] })
      queryClient.invalidateQueries({ queryKey: ['usage'] })
      navigate(`/run/${res.thread_id}`)
    },
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setShowErrors(true)
    if (validateProductContext(context).length > 0 || countFeatureRequests(featureText) === 0) return

    mutation.mutate(
      buildStartRunPayload({ ...context, feature_requests_text: featureText, model_alias: modelAlias, hitl_enabled: hitl, tc_enabled: testCases })
    )
  }

  return (
    <div className="max-w-2xl">
      <h1 className="font-display font-semibold text-2xl text-ink mb-6">New Run</h1>

      <form onSubmit={handleSubmit} noValidate className="space-y-5">
        <ProductContextForm values={context} onChange={setContext} showErrors={showErrors} />
        <FeatureRequestInput value={featureText} onChange={setFeatureText} showErrors={showErrors} />

        <section className="bg-white border border-border rounded-lg p-5 space-y-4">
          <h2 className="font-medium text-sm text-ink">Options</h2>
          {models.length > 0 && (
            <div>
              <label htmlFor="model_alias" className="block text-xs text-muted mb-1">Model</label>
              <select
                id="model_alias"
                className="border border-border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt"
                value={modelAlias}
                onChange={e => setModelAlias(e.target.value)}
              >
                <option value="">Default</option>
                {models.map(m => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>
          )}
          <label className="flex items-start gap-2 text-sm text-ink">
            <input type="checkbox" className="mt-0.5" checked={testCases} onChange={e => setTestCases(e.target.checked)} />
            <span>
              Generate test cases
              <span className="block text-xs text-muted">Turn each acceptance criterion into functional, negative and edge test cases.</span>
            </span>
          </label>
          <label className="flex items-start gap-2 text-sm text-ink">
            <input type="checkbox" className="mt-0.5" checked={hitl} onChange={e => setHitl(e.target.checked)} />
            <span>
              Human review after each stage
              <span className="block text-xs text-muted">Pause so you can approve, edit or reject items before the next stage is generated.</span>
            </span>
          </label>
        </section>

        {mutation.isError && (
          <div role="alert" className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-md px-4 py-3">
            {describeError(mutation.error)}
            {isLimitReached(mutation.error) && (
              <div className="mt-3">
                <UpgradeActions />
              </div>
            )}
          </div>
        )}

        <GenerateButton
          type="submit"
          loading={mutation.isPending}
          loadingLabel="Generating requirements…"
          className="w-full py-3 text-base"
        >
          Generate Requirements
        </GenerateButton>
      </form>
    </div>
  )
}
