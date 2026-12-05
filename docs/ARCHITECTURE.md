# Architecture

```mermaid
flowchart LR
  UI[React workspace] --> API[FastAPI REST and SSE]
  API --> R[Shared runtime]
  R --> E[Manual or LangGraph engine]
  E --> P[Mock or Ollama]
  E --> T[Registry, policy, executor]
  T --> M[Bundled MCP subprocess]
  R --> DB[(Application SQLite)]
  E --> G[(Graph checkpoints)]
```

The runtime owns provider adaptation, tool validation, permissions, approval binding, observations, and deterministic limits. The manual engine drives the transition loop explicitly. LangGraph routes between typed model, tool, and approval nodes and persists the run thread. Its checkpoint tracks orchestration position and selected state fields. The application database stores the canonical queue and audit state.

The run record tracks counters, budget, transcript, pending proposal, and final response. Messages persist conversation context across runs. Observations tie back to call IDs. A graph checkpoint can lag behind an application write. A unique receipt in the task transaction allows replay to recover the committed result. Replay of a read or model step can incur a second request if the earlier process died before persisting its result.

A human decision binds to the validated call and tool version. The executor rechecks approval and cancellation under the SQLite writer lock. A recovery task resumes eligible runs and processes expired approvals. Waiting for a human stays outside the active execution budget.

The timeline consumes persisted SSE events. Reconnects use the last event ID to fetch missed entries. Trace export retains event kinds and timing while removing objective, arguments, observations and replies. FastAPI serves the API contract at **/docs**.

The one-process MVP uses two SQLite files under a dedicated data directory. MCP uses a bundled stdio subprocess and the application's synthetic catalog. Distributed workers would require durable leases, shared coordination, and revised recovery semantics.
