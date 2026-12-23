import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import ExportModal from '../src/components/ExportModal'
import PipelineView from '../src/pages/PipelineView'
import { exportRun, filenameFromDisposition } from '../src/utils/api'
import type { Requirement, RunDetail } from '../src/types'

const base = { parent_ids: [], source_ids: [], is_existing: false, is_moved: false }
const item = (id: string, level: Requirement['level']): Requirement => ({ ...base, id, level, title: id, description: 'd' })

const run = (over: Partial<RunDetail> = {}): RunDetail => ({
  thread_id: 't-1', created_at: null, status: 'completed', product_name: 'Acme', model_alias: 'gpt-4.1',
  stories_count: 1, tasks_count: 1, ac_count: 0, tc_count: 0, duration_ms: 1,
  feature_requests: [], user_stories: [item('US-001', 'user_story')], tasks: [item('TASK-001', 'task')],
  acceptance_criteria: [], test_cases: [],
  ...over,
})

function fileResponse(disposition: string | null = 'attachment; filename="acme-t1-requirements.xlsx"') {
  return {
    ok: true, status: 200,
    headers: { get: (name: string) => (name.toLowerCase() === 'content-disposition' ? disposition : null) },
    blob: () => Promise.resolve(new Blob(['x'])),
    text: () => Promise.resolve(''),
  }
}

const withClient = (ui: React.ReactElement) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
    {ui}
  </QueryClientProvider>
)

let fetchFn: ReturnType<typeof vi.fn>
let clicked: Array<{ download: string; href: string }>

beforeEach(() => {
  fetchFn = vi.fn(() => Promise.resolve(fileResponse()))
  vi.stubGlobal('fetch', fetchFn)
  clicked = []
  URL.createObjectURL = vi.fn(() => 'blob:fake')
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    clicked.push({ download: this.download, href: this.href })
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('ExportModal', () => {
  it('offers the four formats (Excel selected) and the stages with their counts', () => {
    render(withClient(<ExportModal run={run()} onClose={vi.fn()} />))
    expect(screen.getByRole('dialog', { name: 'Export run' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: /Excel/ })).toBeChecked()
    for (const name of [/Markdown/, /Jira CSV/, /JSON/]) expect(screen.getByRole('radio', { name })).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: /User Stories/ })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: /Tasks/ })).toBeChecked()
  })

  it('disables stages that have no items and leaves them unselected', () => {
    render(withClient(<ExportModal run={run()} onClose={vi.fn()} />))
    for (const name of [/Acceptance Criteria/, /Test Cases/]) {
      expect(screen.getByRole('checkbox', { name })).toBeDisabled()
      expect(screen.getByRole('checkbox', { name })).not.toBeChecked()
    }
  })

  it('downloads the chosen format and stages, then closes', async () => {
    const onClose = vi.fn()
    render(withClient(<ExportModal run={run()} onClose={onClose} />))
    await userEvent.click(screen.getByRole('radio', { name: /Jira CSV/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /User Stories/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Export' }))

    await waitFor(() => expect(onClose).toHaveBeenCalled())
    const url = String(fetchFn.mock.calls[0][0])
    expect(url).toContain('/runs/t-1/export?')
    expect(new URL(url).searchParams.get('format')).toBe('jira_csv')
    expect(new URL(url).searchParams.get('stages')).toBe('tasks')
    expect(clicked).toEqual([{ download: 'acme-t1-requirements.xlsx', href: 'blob:fake' }])
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:fake')
  })

  it('cannot export with no stage selected', async () => {
    render(withClient(<ExportModal run={run()} onClose={vi.fn()} />))
    await userEvent.click(screen.getByRole('checkbox', { name: /User Stories/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Tasks/ }))
    expect(screen.getByRole('button', { name: 'Export' })).toBeDisabled()
  })

  it('shows the server error and stays open when the export fails', async () => {
    fetchFn.mockResolvedValueOnce({ ok: false, status: 422, text: () => Promise.resolve('Unknown format') })
    const onClose = vi.fn()
    render(withClient(<ExportModal run={run()} onClose={onClose} />))
    await userEvent.click(screen.getByRole('button', { name: 'Export' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown format')
    expect(onClose).not.toHaveBeenCalled()
    expect(clicked).toEqual([])
  })

  it('closes with Escape, the ✕ button and Cancel', async () => {
    const onClose = vi.fn()
    render(withClient(<ExportModal run={run()} onClose={onClose} />))
    await userEvent.keyboard('{Escape}')
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(3)
  })
})

describe('Export button on the run page', () => {
  function mount(body: RunDetail) {
    fetchFn.mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve('') })
    return render(withClient(
      <MemoryRouter initialEntries={['/run/t-1']}>
        <Routes><Route path="/run/:threadId" element={<PipelineView />} /></Routes>
      </MemoryRouter>
    ))
  }

  it('opens the export dialog', async () => {
    mount(run())
    await userEvent.click(await screen.findByRole('button', { name: 'Export' }))
    expect(screen.getByRole('dialog', { name: 'Export run' })).toBeInTheDocument()
  })

  it('is hidden while the run has nothing to export', async () => {
    mount(run({ user_stories: [], tasks: [] }))
    await screen.findByText('Acme')
    expect(screen.queryByRole('button', { name: 'Export' })).not.toBeInTheDocument()
  })
})

describe('export api helpers', () => {
  it('reads the file name from Content-Disposition, with and without quotes', () => {
    expect(filenameFromDisposition('attachment; filename="a-b.xlsx"', 'x')).toBe('a-b.xlsx')
    expect(filenameFromDisposition('attachment; filename=a-b.csv', 'x')).toBe('a-b.csv')
    expect(filenameFromDisposition(null, 'fallback.md')).toBe('fallback.md')
  })

  it('falls back to a name with the format extension', async () => {
    fetchFn.mockResolvedValueOnce(fileResponse(null))
    expect((await exportRun('t-1', 'markdown', ['tasks'])).filename).toBe('requirements.md')
  })

  it('url-encodes the thread id', async () => {
    await exportRun('a/b', 'json', ['tasks', 'test_cases'])
    const url = String(fetchFn.mock.calls[0][0])
    expect(url).toContain('/runs/a%2Fb/export?')
    expect(new URL(url).searchParams.get('stages')).toBe('tasks,test_cases')
  })
})
