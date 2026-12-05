import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity, ArrowDownToLine, ArrowUp, Blocks, ChevronRight, CircleStop, Compass,
  History, MessageSquare, Plus, ShieldCheck, Terminal, Trash2, Workflow,
} from 'lucide-react'
import './style.css'

type Session = { id: string; title: string; messages?: { role: string; content: string }[] }
type Tool = { id: string; display_name: string; description: string; enabled: boolean;
  effect: string; category: string; parameters: object }
type Run = { id: string; status: string; reason: string | null; mode: string; provider: string;
  objective: string; result: string | null; pending: string | null; calls: number;
  iteration: number; active_seconds: number; usage: { input: number; output: number } | null }
type Entry = { id: number; kind: string; created: string; detail: object }
type Approval = { id: string; tool: string; effect: string; expires: string; arguments: object }
type Page = 'workspace' | 'tools' | 'history'
const base = '/api/v1'
const active = new Set(['created', 'running', 'waiting', 'resuming'])
const starters = [
  { icon: Workflow, title: 'Chain two tools', objective: 'Total my pending high-priority tasks in hours' },
  { icon: ShieldCheck, title: 'Review a write', objective: 'Create task: Review the launch checklist' },
  { icon: Blocks, title: 'Search the catalog', objective: 'Find products below ₹5,000' },
]

async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(base + path, {
    method, headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Request failed.')
  }
  return response.status === 204 ? undefined as T : response.json()
}

const pretty = (kind: string) => kind.replaceAll('_', ' ')
const stamp = (value: string) => new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })

function Inspector({ run, events, onDecision }: {
  run?: Run; events: Entry[]; onDecision: (id: string, action: string) => void
}) {
  const proposed = events.findLast((item) => item.kind === 'approval_requested')
  const approval = proposed?.detail as Approval | undefined
  return <aside className="inspector" aria-label="Execution inspector">
    <div className="panel-title"><Activity size={18} /> Execution trace</div>
    {run ? <>
      <div className="stats">
        <div><strong>{run.iteration}</strong><span>Model calls</span></div>
        <div><strong>{run.calls}</strong><span>Tool calls</span></div>
        <div><strong>{run.active_seconds.toFixed(2)}s</strong><span>Active time</span></div>
      </div>
      {run.usage && <p className="usage">{run.usage.input} input · {run.usage.output} output tokens</p>}
      {run.status === 'waiting' && approval && run.pending === approval.id && <section className="approval">
        <h3><ShieldCheck size={17} /> Approval required</h3>
        <p>{approval.effect}</p>
        <pre>{JSON.stringify(approval.arguments, null, 2)}</pre>
        <p>Expires at {stamp(approval.expires)}</p>
        <div className="row">
          <button className="primary" onClick={() => onDecision(approval.id, 'approve')}>Approve</button>
          <button onClick={() => onDecision(approval.id, 'reject')}>Reject</button>
        </div>
      </section>}
      <ol className="trace">
        {events.map((item) => <li key={item.id}>
          <details>
            <summary><span>{pretty(item.kind)}</span><time>{stamp(item.created)}</time></summary>
            <pre>{JSON.stringify(item.detail, null, 2)}</pre>
          </details>
        </li>)}
      </ol>
      <a className="export" href={base + '/runs/' + run.id + '/export'} download={`toolpilot-${run.id}.json`}>
        <ArrowDownToLine size={15} /> Export sanitized trace
      </a>
    </> : <div className="trace-empty"><Terminal size={27} /><p>Run an objective to see model calls, tool results, and approval decisions.</p></div>}
  </aside>
}

export function Workspace() {
  const client = useQueryClient()
  const [page, setPage] = useState<Page>('workspace')
  const [session, setSession] = useState('')
  const [selectedRun, setRun] = useState('')
  const [objective, setObjective] = useState('')
  const [mode, setMode] = useState('manual')
  const [provider, setProvider] = useState('mock')
  const [model, setModel] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [events, setEvents] = useState<Entry[]>([])
  const [statusFilter, setStatusFilter] = useState('')
  const [modeFilter, setModeFilter] = useState('')
  const [search, setSearch] = useState('')
  const [tokenCap, setTokenCap] = useState('')
  const [costCap, setCostCap] = useState('')
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => api<Session[]>('/sessions') })
  const detail = useQuery({ queryKey: ['session', session], enabled: !!session,
    queryFn: () => api<Session>('/sessions/' + session) })
  const tools = useQuery({ queryKey: ['tools'], queryFn: () => api<Tool[]>('/tools') })
  const mcp = useQuery({ queryKey: ['mcp'], queryFn: () => api<{ enabled: boolean }>('/mcp/connections') })
  const providers = useQuery({ queryKey: ['providers'],
    queryFn: () => api<{ id: string; models: string[] }[]>('/providers') })
  const ollamaModels = useQuery({ queryKey: ['ollama-models'], enabled: provider === 'ollama',
    queryFn: () => api<{ available: boolean; models: string[] }>('/providers/ollama/models') })
  const history = useQuery({ queryKey: ['history', statusFilter, modeFilter, search], enabled: page === 'history',
    queryFn: () => api<Run[]>('/runs?' + new URLSearchParams({
      ...(statusFilter ? { status: statusFilter } : {}), ...(modeFilter ? { mode: modeFilter } : {}), ...(search ? { search } : {}),
    })) })
  const sessionRuns = useQuery({ queryKey: ['session-runs', session], enabled: !!session,
    queryFn: () => api<Run[]>('/runs?session_id=' + session) })
  const runId = selectedRun || sessionRuns.data?.[0]?.id || ''
  const run = useQuery({ queryKey: ['run', runId], enabled: !!runId,
    queryFn: () => api<Run>('/runs/' + runId) })
  const defaultModel = ollamaModels.data?.models[0]
    ?? providers.data?.find((item) => item.id === 'ollama')?.models[0] ?? 'qwen3:4b'
  const current = run.data

  useEffect(() => {
    setEvents([])
    if (!runId || typeof EventSource === 'undefined') return
    const stream = new EventSource(base + '/runs/' + runId + '/events')
    stream.onmessage = (message) => {
      const entry: Entry = JSON.parse(message.data)
      setEvents((items) => items.some((item) => item.id === entry.id) ? items : [...items, entry])
      void client.invalidateQueries({ queryKey: ['run', runId] })
      if (entry.kind === 'terminal') {
        stream.close()
        void client.invalidateQueries({ queryKey: ['session'] })
        void client.invalidateQueries({ queryKey: ['history'] })
        void client.invalidateQueries({ queryKey: ['session-runs'] })
      }
    }
    return () => stream.close()
  }, [runId, client])

  async function act(task: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await task() }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Request failed.') }
    finally { setBusy(false) }
  }

  function openSession(id: string) {
    setSession(id)
    setRun('')
    setPage('workspace')
  }

  async function newSession(title = 'New session') {
    const item = await api<Session>('/sessions', 'POST', { title })
    openSession(item.id)
    await client.invalidateQueries({ queryKey: ['sessions'] })
    return item.id
  }

  function submit() {
    const value = objective.trim()
    if (!value || busy) return
    void act(async () => {
      const id = session || await newSession(value.slice(0, 80))
      const item = await api<Run>(`/sessions/${id}/runs`, 'POST', {
        objective: value, mode, provider, model: provider === 'ollama' ? model || defaultModel : null,
        ...(tokenCap ? { limits: { token_cap: Number(tokenCap) } } : {}),
        ...(costCap && provider === 'ollama' ? { cost_cap: Number(costCap) } : {}),
      })
      setRun(item.id)
      setObjective('')
      await client.invalidateQueries({ queryKey: ['session', id] })
    })
  }

  const nav = [
    { id: 'workspace' as const, name: 'Workspace', icon: MessageSquare },
    { id: 'tools' as const, name: 'Tool registry', icon: Blocks },
    { id: 'history' as const, name: 'Run history', icon: History },
  ]
  const queryError = [sessions, detail, tools, mcp, history, run].find((item) => item.isError)?.error
  const visibleError = error || queryError?.message

  return <div className="layout">
    <aside className="sidebar">
      <a href="/" className="brand"><span><Compass size={23} /></span><strong>ToolPilot</strong></a>
      <button className="new" disabled={busy} onClick={() => void act(async () => { await newSession() })}>
        <Plus size={17} /> New session
      </button>
      <nav aria-label="Workspace navigation">
        {nav.map(({ id, name, icon: Icon }) => <button key={id} className={page === id ? 'current' : ''}
          aria-current={page === id ? 'page' : undefined} onClick={() => setPage(id)}>
          <Icon size={17} /> {name}
        </button>)}
      </nav>
      <p className="section-label">Sessions</p>
      <div className="sessions">
        {sessions.data?.map((item) => <button key={item.id} title={item.title}
          className={item.id === session ? 'current' : ''} onClick={() => openSession(item.id)}>
          <MessageSquare size={14} /> <span>{item.title}</span>
        </button>)}
      </div>
      <div className="local"><i /> Local workspace</div>
    </aside>

    <main>
      <header className="topbar">
        <h1>{page === 'workspace' ? 'Agent workspace' : page === 'tools' ? 'Tool registry' : 'Run history'}</h1>
        {page === 'workspace' && session && <button aria-label="Delete session" title="Delete session"
          disabled={busy || !!current && active.has(current.status)}
          onClick={() => { if (window.confirm('Delete this session and its history?')) void act(async () => {
            await api(`/sessions/${session}`, 'DELETE')
            openSession('')
            await client.invalidateQueries({ queryKey: ['sessions'] })
          }) }}><Trash2 size={16} /></button>}
      </header>
      {visibleError && <p className="error" role="alert">{visibleError}</p>}
      {page === 'workspace' && <>
        <section className="conversation" aria-label="Conversation">
          {detail.data?.messages?.length ? detail.data.messages.map((message, index) =>
            <div className={`message ${message.role}`} key={index}>
              <strong>{message.role === 'assistant' ? 'ToolPilot' : 'You'}</strong>
              <p>{message.content}</p>
            </div>) : <div className="welcome">
              <div className="hero-icon"><Compass size={34} /></div>
              <h2>What would you like to do?</h2>
              <p>Give the agent an objective and follow each step in the execution trace.</p>
              <div className="starters">
                {starters.map(({ icon: Icon, title, objective }) => <button key={title} onClick={() => setObjective(objective)}>
                  <Icon size={19} /><span>{title}</span><ChevronRight size={15} />
                </button>)}
              </div>
            </div>}
          {current && current.status !== 'completed' && <p className="status" role="status">
            {pretty(current.status)}{current.reason ? ` · ${pretty(current.reason)}` : ''}
          </p>}
        </section>
        <form className="composer" onSubmit={(event) => { event.preventDefault(); submit() }}>
          <textarea aria-label="Objective" placeholder="Enter an objective…" maxLength={4000}
            value={objective} onChange={(event) => setObjective(event.target.value)} />
          <div className="composer-controls">
            <div className="row">
              <select aria-label="Execution mode" value={mode} onChange={(event) => setMode(event.target.value)}>
                <option value="manual">Manual agent</option><option value="graph">LangGraph</option>
                <option value="direct">Direct response</option>
              </select>
              <select aria-label="Provider" value={provider} onChange={(event) => setProvider(event.target.value)}>
                <option value="mock">Mock · simulated</option><option value="ollama">Ollama</option>
              </select>
              {provider === 'ollama' && <>
                <input aria-label="Ollama model" list="ollama-models" placeholder={defaultModel}
                  value={model} onChange={(event) => setModel(event.target.value)} />
                <datalist id="ollama-models">
                  {ollamaModels.data?.models.map((name) => <option key={name} value={name} />)}
                </datalist>
                {ollamaModels.data?.available === false && <small>Ollama unavailable</small>}
              </>}
            </div>
            {current && active.has(current.status)
              ? <button type="button" aria-label="Cancel run" onClick={() => void act(async () => {
                await api('/runs/' + current.id + '/cancel', 'POST')
              })}><CircleStop size={19} /></button>
              : <button className="primary send" aria-label="Submit objective" disabled={!objective.trim() || busy}><ArrowUp size={20} /></button>}
          </div>
          <details className="budget">
            <summary>Run budget</summary>
            <div className="row">
              <label>Token cap <input type="number" min="512" max="200000" placeholder="24000"
                value={tokenCap} onChange={(event) => setTokenCap(event.target.value)} /></label>
              {provider === 'ollama' && <label>Estimated cost cap
                <input type="number" min="0.000001" max="1000" step="any"
                  value={costCap} onChange={(event) => setCostCap(event.target.value)} /></label>}
            </div>
          </details>
        </form>
      </>}
      {page === 'tools' && <section className="content">
        <div className="mcp row"><Blocks size={21} /><div><strong>ToolPilot MCP</strong>
          <p>{mcp.data?.enabled ? 'Discovered · local stdio' : 'Disconnected'}</p></div>
          <button disabled={busy} onClick={() => void act(async () => {
            await api('/mcp/connections/toolpilot/' + (mcp.data?.enabled ? 'disconnect' : 'connect'), 'POST')
            await Promise.all([client.invalidateQueries({ queryKey: ['mcp'] }), client.invalidateQueries({ queryKey: ['tools'] })])
          })}>{mcp.data?.enabled ? 'Disconnect' : 'Connect'}</button>
        </div>
        {tools.data?.map((tool) => <article className="tool" key={tool.id}>
          <div className="row"><h2>{tool.display_name}</h2>
            <label><input type="checkbox" aria-label={`Enable ${tool.display_name}`} checked={tool.enabled}
              onChange={(event) => {
                const enabled = event.target.checked
                void act(async () => {
                  await api('/tools/' + tool.id + '/configuration', 'PATCH', { enabled })
                  await client.invalidateQueries({ queryKey: ['tools'] })
                })
              }} /> Enabled</label></div>
          <p>{tool.description}</p>
          <details><summary>{tool.category} · {tool.effect === 'write' ? 'Requires approval' : 'Read-only'} · Input schema</summary>
            <pre>{JSON.stringify(tool.parameters, null, 2)}</pre></details>
        </article>)}
      </section>}
      {page === 'history' && <section className="content">
        <div className="row filters">
          <input type="search" aria-label="Search run objectives" placeholder="Search objectives"
            maxLength={100} value={search} onChange={(event) => setSearch(event.target.value)} />
          <select aria-label="Filter by status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="">All statuses</option>
            {['completed', 'waiting', 'failed', 'limited', 'cancelled', 'stopped', 'timed_out'].map(
              (status) => <option key={status} value={status}>{pretty(status)}</option>)}
          </select>
          <select aria-label="Filter by mode" value={modeFilter} onChange={(event) => setModeFilter(event.target.value)}>
            <option value="">All modes</option><option value="manual">Manual</option>
            <option value="graph">LangGraph</option><option value="direct">Direct</option>
          </select>
        </div>
        {history.data?.map((item) => <button key={item.id} className="history"
          aria-pressed={selectedRun === item.id} onClick={() => setRun(item.id)}>
          <span>{item.objective}</span><small>{item.mode} · {pretty(item.status)}</small><ChevronRight size={16} />
        </button>)}
        {history.data?.length === 0 && <p>No runs match these filters.</p>}
      </section>}
    </main>

    <Inspector run={current} events={events} onDecision={(id, decision) => void act(async () => {
      await api(`/approvals/${id}/${decision}`, 'POST')
      await client.invalidateQueries({ queryKey: ['run', runId] })
    })} />
  </div>
}

const root = document.getElementById('root')
if (root) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  createRoot(root).render(<QueryClientProvider client={queryClient}><Workspace /></QueryClientProvider>)
}
