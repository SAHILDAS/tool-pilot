import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Workspace } from './main'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('a sample objective can create a session and run', async () => {
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST' && url.endsWith('/sessions')) return Response.json({ id: 'demo' })
    if (init?.method === 'POST') return Response.json({ id: 'run-1' })
    if (url.endsWith('/connections')) return Response.json({ enabled: false })
    if (url.endsWith('/sessions/demo')) return Response.json({ messages: [] })
    return Response.json([])
  })
  vi.stubGlobal('fetch', fetcher)
  render(<QueryClientProvider client={new QueryClient()}><Workspace /></QueryClientProvider>)
  fireEvent.click(screen.getByRole('button', { name: 'Chain two tools' }))
  const objective = 'Total my pending high-priority tasks in hours'
  expect((screen.getByRole('textbox', { name: 'Objective' }) as HTMLTextAreaElement).value).toBe(objective)
  fireEvent.click(screen.getByRole('button', { name: 'Submit objective' }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/v1/sessions/demo/runs',
    expect.objectContaining({ method: 'POST', body: expect.stringContaining(objective) })))
})

test('registry exposes the approval requirement and tool toggle', async () => {
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'PATCH') return Response.json({ enabled: false })
    if (url.endsWith('/tools')) return Response.json([{
      id: 'local.create_task', display_name: 'Create Task', enabled: true,
      description: 'Create a local task', effect: 'write', category: 'local', parameters: {},
    }])
    return Response.json([])
  })
  vi.stubGlobal('fetch', fetcher)
  render(<QueryClientProvider client={new QueryClient()}><Workspace /></QueryClientProvider>)
  fireEvent.click(screen.getByRole('button', { name: 'Tool registry' }))
  expect(await screen.findByText(/Requires approval/)).toBeTruthy()
  fireEvent.click(screen.getByRole('checkbox', { name: 'Enable Create Task' }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/v1/tools/local.create_task/configuration',
    expect.objectContaining({ method: 'PATCH', body: '{"enabled":false}' })))
})

test('the inspector displays exact approval arguments and can reject', async () => {
  class TestStream {
    onmessage?: (event: { data: string }) => void
    constructor() {
      queueMicrotask(() => this.onmessage?.({ data: JSON.stringify({
        id: 4, kind: 'approval_requested', created: '2026-12-05T00:00:00Z',
        detail: { id: 'approval', tool: 'local.create_task', effect: 'Create a task',
          expires: '2026-12-05T00:15:00Z', arguments: { title: 'Review launch' } },
      }) }))
    }
    close() {}
  }
  const pending = {
    id: 'run', status: 'waiting', mode: 'graph', provider: 'mock', pending: 'approval',
    objective: 'Create task: Review launch', iteration: 1, calls: 1, active_seconds: .1,
  }
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST') return Response.json({ id: 'run' })
    if (url.endsWith('/sessions')) return Response.json([{ id: 'demo', title: 'Launch' }])
    if (url.includes('session_id=')) return Response.json([pending])
    if (url.endsWith('/runs/run')) return Response.json(pending)
    return Response.json([])
  })
  vi.stubGlobal('EventSource', TestStream)
  vi.stubGlobal('fetch', fetcher)
  render(<QueryClientProvider client={new QueryClient()}><Workspace /></QueryClientProvider>)
  fireEvent.click(await screen.findByRole('button', { name: 'Launch' }))
  expect(await screen.findByRole('heading', { name: 'Approval required' })).toBeTruthy()
  expect(screen.getAllByText(/"title": "Review launch"/).length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: 'Reject' }))
  await waitFor(() => expect(fetcher).toHaveBeenCalledWith('/api/v1/approvals/approval/reject',
    expect.objectContaining({ method: 'POST' })))
})
