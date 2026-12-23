import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { buildStartRunPayload, getConfig, getRun, listRuns, startRun } from '../src/utils/api'

const fetchMock = vi.fn()

function ok(body: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve('') })
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('buildStartRunPayload', () => {
  const form = {
    product_name: 'Acme',
    overview: '',
    tech_stack: 'Python',
    primary_users: '',
    feature_requests_text: 'Login\n\n  Export data  \n',
    model_alias: '',
  }

  it('creates one numbered feature request per non-blank line', () => {
    const { feature_requests } = buildStartRunPayload(form)
    expect(feature_requests).toEqual([
      { id: 'FR-001', level: 'feature_request', title: 'Login', description: 'Login' },
      { id: 'FR-002', level: 'feature_request', title: 'Export data', description: 'Export data' },
    ])
  })

  it('maps product context and drops empty optional fields', () => {
    const { product_context, model_alias } = buildStartRunPayload(form)
    expect(product_context).toEqual({
      product_name: 'Acme',
      overview: undefined,
      tech_stack: 'Python',
      primary_users: undefined,
    })
    expect(model_alias).toBeUndefined()
  })

  it('passes through a chosen model', () => {
    expect(buildStartRunPayload({ ...form, model_alias: 'gpt-4o' }).model_alias).toBe('gpt-4o')
  })
})

describe('startRun', () => {
  it('POSTs JSON to /start', async () => {
    fetchMock.mockReturnValue(ok({ thread_id: 't-1', status: 'completed' }))
    const payload = buildStartRunPayload({
      product_name: 'Acme',
      feature_requests_text: 'Login',
    })

    const res = await startRun(payload)

    expect(res.thread_id).toBe('t-1')
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/start$/)
    expect(init.method).toBe('POST')
    expect(init.headers['Content-Type']).toBe('application/json')
    const body = JSON.parse(init.body)
    expect(body.feature_requests).toHaveLength(1)
    expect(body.feature_requests[0]).toMatchObject({ id: 'FR-001', level: 'feature_request', title: 'Login' })
    expect(body.product_context.product_name).toBe('Acme')
  })

  it('throws the response text on a non-2xx status', async () => {
    fetchMock.mockReturnValue(
      Promise.resolve({ ok: false, status: 422, text: () => Promise.resolve('bad input'), json: () => Promise.resolve({}) })
    )
    await expect(startRun({ feature_requests: [] })).rejects.toThrow('bad input')
  })

  it('falls back to the HTTP status when the error body is empty', async () => {
    fetchMock.mockReturnValue(
      Promise.resolve({ ok: false, status: 500, text: () => Promise.resolve(''), json: () => Promise.resolve({}) })
    )
    await expect(startRun({ feature_requests: [] })).rejects.toThrow('HTTP 500')
  })
})

describe('read endpoints', () => {
  it('getConfig hits /config', async () => {
    fetchMock.mockReturnValue(ok({ default_model: 'gpt-4.1', allowed_models: [], ia_enabled: true }))
    await getConfig()
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/config$/)
  })

  it('listRuns passes the limit', async () => {
    fetchMock.mockReturnValue(ok([]))
    await listRuns(10)
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/runs\?limit=10$/)
  })

  it('getRun encodes the thread id', async () => {
    fetchMock.mockReturnValue(ok({}))
    await getRun('a/b c')
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/runs\/a%2Fb%20c$/)
  })
})
