# Agent engineering interview questions

## Beginner

| # | Question | Answer prompt |
| --- | --- | --- |
| 1 | What makes a system agentic? | Observe outcomes, choose actions, and pursue an objective. |
| 2 | How does a chatbot differ from a tool-calling agent? | Text generation versus a decision loop with application actions. |
| 3 | Where is autonomy in ToolPilot? | Choice of next proposal within a bounded catalog and execution budget. |
| 4 | Who executes a tool call? | Application runtime dispatches a registered handler. |
| 5 | What does a tool schema describe? | Accepted structured arguments and their constraints. |
| 6 | How does the model know which tools exist? | Provider request includes a filtered tool manifest. |
| 7 | What happens to malformed arguments? | Runtime rejects them and records a structured observation. |
| 8 | Why does a tool proposal need an ID? | Match requests, observations, approvals, receipts and trace entries. |
| 9 | What is an observation? | Structured result of an attempted action. |
| 10 | What is a reactive agent? | An agent that chooses the next action using current state and observations. |
| 11 | How does a deterministic workflow differ? | Application code fixes the step sequence. |
| 12 | What does RAG supply? | Retrieved context for a generation task. |
| 13 | What is a model iteration? | One provider decision turn, which can propose multiple calls. |
| 14 | Why track conversation state? | Carry relevant prior turns across objectives and runs. |
| 15 | Why track execution state separately? | Resume pending work, record decisions and enforce limits. |
| 16 | Why use a deterministic mock? | Repeatable regression and safety behavior without inference. |
| 17 | What makes a tool read-only? | Invocation leaves protected application state unchanged. |
| 18 | When is approval useful? | Before executing actions with meaningful side effects. |
| 19 | What does an execution trace capture? | Observed calls, policy decisions, outputs, timings and transitions. |
| 20 | Why limit iterations? | A provider can repeat proposals or fail to recognize completion. |

## Intermediate

| # | Question | Answer prompt |
| --- | --- | --- |
| 21 | What does ReAct contribute? | Interleave decision steps and environment observations. |
| 22 | When do you need sequential tool calls? | A later call depends on earlier output or must preserve effect ordering. |
| 23 | When is batching different from parallel execution? | A model can propose several calls that the executor still handles one at a time. |
| 24 | What makes a useful tool description? | Clear purpose, limits, meaningful names, and units. |
| 25 | How do you choose a tool alias? | Create a stable validated mapping with no collisions. |
| 26 | What happens when a tool is disabled after selection? | Recheck current policy before execution. |
| 27 | How does the app enforce a token budget? | Estimate before requesting, reserve output allowance, reconcile actual usage. |
| 28 | Why separate approval wait time from active time? | Operational latency and human response time measure different things. |
| 29 | How would you detect a loop? | Compare canonical proposals and track repeated lack of progress. |
| 30 | How do you cancel a run safely? | Preserve the request, check at boundaries, reconcile any committed effect. |
| 31 | How do LangChain and LangGraph differ? | Integration and interface ecosystem versus graph execution and persistence. |
| 32 | Why choose LangGraph over a custom loop? | Use graph routing, persistence, interrupts and resumability. |
| 33 | What does a reducer do? | Define how state updates combine. |
| 34 | What does a checkpoint store? | Enough execution position and data to resume a thread. |
| 35 | Why is a thread ID important? | It selects the durable execution history used for resume. |
| 36 | What happens when a LangGraph interrupt resumes? | The paused node re-enters and receives the resumed value. |
| 37 | What is MCP's role? | Standardize capability negotiation, discovery and invocation. |
| 38 | Can MCP handle ToolPilot's orchestration on its own? | The host still decides sequencing, approval and policy. |
| 39 | How do you resume an SSE consumer? | Reconnect with its last event cursor and replay missed events. |
| 40 | How do you evaluate a multi-tool sequence? | Assert dependencies, required actions, forbidden actions and final effects. |

## Experienced engineer

| # | Question | Answer prompt |
| --- | --- | --- |
| 41 | How does an agent recover after restart? | Load durable state, reconcile approval and receipts, then resume safe boundaries. |
| 42 | How do you prevent duplicate effects after checkpoint recovery? | Commit a stable execution receipt with the side effect. |
| 43 | What if an external tool times out after it might have committed? | Classify as uncertain, reconcile via status or idempotency, avoid blind retries. |
| 44 | Why bind approval to canonical arguments? | Ensure the executed action matches what the human reviewed. |
| 45 | How should you handle a late or conflicting decision? | Conditional update, expiration, and a consistent recorded outcome. |
| 46 | What remains possible with prompt injection after policy checks? | Misleading text or allowed calls can still be influenced. |
| 47 | How do MCP descriptions become prompt injection input? | Discovery can supply untrusted descriptions that enter the tool manifest. |
| 48 | How do you limit credentials inherited by an MCP process? | Start approved commands with a minimal environment. |
| 49 | How do you preserve evaluation independence? | Version cases, isolate state, and separate development fixtures from held-out tests. |
| 50 | How do you measure task success? | Assert outcome and side effects independently of tool count or fluent text. |
| 51 | How do you measure tool selection accuracy? | Compare required, permitted and observed calls with appropriate denominators. |
| 52 | How do you separate model and application failure? | Inspect raw proposals, schema errors, policy decisions, execution results and termination. |
| 53 | Why can two valid runs use different tool sequences? | Tool choice may be equivalent when only some dependencies constrain order. |
| 54 | How do you compare engines fairly? | Same provider, configuration, fixture, objective, budgets and measurements. |
| 55 | How do you measure approval compliance? | Check required pauses, blocked writes, exact authorized effects and rejected replays. |
| 56 | How do you design a production agent platform? | Tenant isolation, authenticated actors, policy ownership, telemetry and recovery boundaries. |
| 57 | How could the MVP support thousands of concurrent executions? | Durable work leasing, provider rate limits, tenant quotas, partitions and backpressure. |
| 58 | How should traces be sanitized? | Keep correlation metadata and redact sensitive payloads according to access scope. |
| 59 | How do you version tools across graph upgrades? | Pin contracts for in-flight calls and migrate or expire incompatible checkpoints. |
| 60 | When is explicit planning justified? | Evaluate dependencies, task complexity, execution cost and replanning needs. |
