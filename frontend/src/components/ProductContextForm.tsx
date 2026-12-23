export interface ProductContextValues {
  product_name: string
  overview: string
  tech_stack: string
  primary_users: string
}

export const EMPTY_PRODUCT_CONTEXT: ProductContextValues = {
  product_name: '',
  overview: '',
  tech_stack: '',
  primary_users: '',
}

/** Returns human-readable errors; empty when the values are valid. */
export function validateProductContext(values: ProductContextValues): string[] {
  const errors: string[] = []
  if (!values.product_name.trim()) errors.push('Product name is required')
  return errors
}

interface Props {
  values: ProductContextValues
  onChange: (values: ProductContextValues) => void
  /** Show validation messages (set after the first submit attempt). */
  showErrors?: boolean
}

const inputCls =
  'w-full border border-border rounded-md px-3 py-2 text-sm text-ink bg-base focus:outline-none focus:border-cobalt transition-colors'

export default function ProductContextForm({ values, onChange, showErrors = false }: Props) {
  const set = (key: keyof ProductContextValues) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>
  ) => onChange({ ...values, [key]: e.target.value })

  const nameInvalid = showErrors && !values.product_name.trim()

  return (
    <section className="bg-white border border-border rounded-lg p-5 space-y-4">
      <h2 className="font-medium text-sm text-ink">Product Context</h2>

      <div>
        <label htmlFor="product_name" className="block text-xs text-muted mb-1">
          Product Name *
        </label>
        <input
          id="product_name"
          required
          aria-invalid={nameInvalid}
          aria-describedby={nameInvalid ? 'product_name_error' : undefined}
          className={`${inputCls} ${nameInvalid ? 'border-rejected' : ''}`}
          value={values.product_name}
          onChange={set('product_name')}
          placeholder="e.g. TaskFlow SaaS"
        />
        {nameInvalid && (
          <p id="product_name_error" role="alert" className="text-xs text-rejected mt-1">
            Product name is required
          </p>
        )}
      </div>

      <div>
        <label htmlFor="overview" className="block text-xs text-muted mb-1">Overview</label>
        <textarea
          id="overview"
          rows={2}
          className={`${inputCls} resize-none`}
          value={values.overview}
          onChange={set('overview')}
          placeholder="One sentence describing what the product does"
        />
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div>
          <label htmlFor="tech_stack" className="block text-xs text-muted mb-1">Tech Stack</label>
          <input
            id="tech_stack"
            className={inputCls}
            value={values.tech_stack}
            onChange={set('tech_stack')}
            placeholder="React, Node.js, PostgreSQL"
          />
        </div>
        <div>
          <label htmlFor="primary_users" className="block text-xs text-muted mb-1">Primary Users</label>
          <input
            id="primary_users"
            className={inputCls}
            value={values.primary_users}
            onChange={set('primary_users')}
            placeholder="SaaS product managers"
          />
        </div>
      </div>
    </section>
  )
}
