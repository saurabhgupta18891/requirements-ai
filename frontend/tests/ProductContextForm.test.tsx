import { useState } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import ProductContextForm, {
  EMPTY_PRODUCT_CONTEXT,
  validateProductContext,
  type ProductContextValues,
} from '../src/components/ProductContextForm'

function Harness({ initial = EMPTY_PRODUCT_CONTEXT, showErrors = false }: {
  initial?: ProductContextValues
  showErrors?: boolean
}) {
  const [values, setValues] = useState(initial)
  return <ProductContextForm values={values} onChange={setValues} showErrors={showErrors} />
}

describe('validateProductContext', () => {
  it('requires a product name', () => {
    expect(validateProductContext(EMPTY_PRODUCT_CONTEXT)).toEqual(['Product name is required'])
  })

  it('treats whitespace-only as empty', () => {
    expect(validateProductContext({ ...EMPTY_PRODUCT_CONTEXT, product_name: '   ' })).toHaveLength(1)
  })

  it('passes with a name; other fields are optional', () => {
    expect(validateProductContext({ ...EMPTY_PRODUCT_CONTEXT, product_name: 'Acme' })).toEqual([])
  })
})

describe('ProductContextForm', () => {
  it('marks product name as required', () => {
    render(<Harness />)
    expect(screen.getByLabelText(/Product Name/)).toBeRequired()
  })

  it('shows no error before a submit attempt', () => {
    render(<Harness />)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows an error for a blank product name once errors are enabled', () => {
    render(<Harness showErrors />)
    expect(screen.getByRole('alert')).toHaveTextContent('Product name is required')
    expect(screen.getByLabelText(/Product Name/)).toHaveAttribute('aria-invalid', 'true')
  })

  it('clears the error once a name is typed', async () => {
    render(<Harness showErrors />)
    await userEvent.type(screen.getByLabelText(/Product Name/), 'Acme')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('reports edits to every field through onChange', async () => {
    render(<Harness />)
    await userEvent.type(screen.getByLabelText(/Product Name/), 'Acme')
    await userEvent.type(screen.getByLabelText('Tech Stack'), 'Python')
    await userEvent.type(screen.getByLabelText('Primary Users'), 'PMs')
    await userEvent.type(screen.getByLabelText('Overview'), 'A tool')
    expect(screen.getByLabelText(/Product Name/)).toHaveValue('Acme')
    expect(screen.getByLabelText('Tech Stack')).toHaveValue('Python')
    expect(screen.getByLabelText('Primary Users')).toHaveValue('PMs')
    expect(screen.getByLabelText('Overview')).toHaveValue('A tool')
  })
})
