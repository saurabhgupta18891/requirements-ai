import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import ReviewModal, { computeEdits } from '../src/components/ReviewModal'
import type { Requirement } from '../src/types'

const item: Requirement = {
  id: 'US-001', level: 'user_story', title: 'Log in', description: 'As a user, I want to log in',
  priority: 'MUST', acceptance_criteria: 'Given x', service: 'auth',
  parent_ids: [], source_ids: [], is_existing: false, is_moved: false,
}

function setup(initial?: Parameters<typeof ReviewModal>[0]['initial']) {
  const onSubmit = vi.fn()
  const onClose = vi.fn()
  render(<ReviewModal item={item} initial={initial} onSubmit={onSubmit} onClose={onClose} />)
  return { onSubmit, onClose }
}

describe('ReviewModal', () => {
  it('shows the item in an accessible dialog', () => {
    setup()
    expect(screen.getByRole('dialog', { name: 'Review US-001' })).toBeInTheDocument()
    expect(screen.getByLabelText('Title')).toHaveValue('Log in')
    expect(screen.getByLabelText('Priority')).toHaveValue('MUST')
  })

  it('approves unchanged: plain "Approve", sends an approve decision', async () => {
    const { onSubmit } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    expect(onSubmit).toHaveBeenCalledWith({ id: 'US-001', action: 'approve' })
  })

  it('includes the comment on approve when one was typed', async () => {
    const { onSubmit } = setup()
    await userEvent.type(screen.getByLabelText(/Comment/), 'Looks good')
    await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
    expect(onSubmit).toHaveBeenCalledWith({ id: 'US-001', action: 'approve', reason: 'Looks good' })
  })

  it('turns into "Approve with changes" once a field is edited and sends only the changed fields', async () => {
    const { onSubmit } = setup()
    expect(screen.queryByRole('button', { name: /with changes/ })).not.toBeInTheDocument()
    await userEvent.clear(screen.getByLabelText('Title'))
    await userEvent.type(screen.getByLabelText('Title'), 'SSO login')
    await userEvent.selectOptions(screen.getByLabelText('Priority'), 'SHOULD')

    await userEvent.click(screen.getByRole('button', { name: /Approve with changes/ }))
    expect(onSubmit).toHaveBeenCalledWith({
      id: 'US-001', action: 'edit', edits: { title: 'SSO login', priority: 'SHOULD' },
    })
  })

  it('requires a comment to reject and does not submit without one', async () => {
    const { onSubmit } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(screen.getByRole('alert')).toHaveTextContent('A comment is required to reject')
    expect(screen.getByLabelText(/Comment/)).toHaveAttribute('aria-invalid', 'true')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('treats a whitespace-only comment as missing', async () => {
    const { onSubmit } = setup()
    await userEvent.type(screen.getByLabelText(/Comment/), '   ')
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('rejects with the typed reason and clears the error as the user types', async () => {
    const { onSubmit } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    await userEvent.type(screen.getByLabelText(/Comment/), 'Too broad')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
    expect(onSubmit).toHaveBeenCalledWith({ id: 'US-001', action: 'reject', reason: 'Too broad' })
  })

  it('closes with the ✕ button, Escape, and a click on the backdrop', async () => {
    const { onClose } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    await userEvent.keyboard('{Escape}')
    await userEvent.click(screen.getByRole('dialog').parentElement!)
    expect(onClose).toHaveBeenCalledTimes(3)
  })

  it('pre-fills from an earlier edit decision when re-opened', () => {
    setup({ id: 'US-001', action: 'edit', edits: { title: 'Earlier edit' }, reason: 'because' })
    expect(screen.getByLabelText('Title')).toHaveValue('Earlier edit')
    expect(screen.getByLabelText(/Comment/)).toHaveValue('because')
    expect(screen.getByRole('button', { name: /Approve with changes/ })).toBeInTheDocument()
  })
})

describe('computeEdits', () => {
  const values = { title: 'Log in', description: 'As a user, I want to log in', acceptance_criteria: 'Given x', priority: 'MUST', service: 'auth' }

  it('is empty when nothing changed (surrounding whitespace ignored)', () => {
    expect(computeEdits(item, { ...values, title: '  Log in ' })).toEqual({})
  })

  it('treats a missing optional field as empty', () => {
    const bare = { ...item, service: undefined, acceptance_criteria: undefined }
    expect(computeEdits(bare, { ...values, service: '', acceptance_criteria: '' })).toEqual({})
    expect(computeEdits(bare, { ...values, service: 'billing', acceptance_criteria: '' })).toEqual({ service: 'billing' })
  })
})
