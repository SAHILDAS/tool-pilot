# ToolPilot project status

Implementation covers all approved MVP phases. The default mock path runs locally with the bundled synthetic dataset. SQLite, Ollama, and local stdio MCP implement the approved architecture. The frontend uses React, TanStack Query, and project CSS. The CLI covers evaluation and side-by-side comparisons. Optional dashboards, authentication, remote MCP, parallel calls, and explicit planning are outside this delivery.

| Phase | Delivered | Verification |
| --- | --- | --- |
| 0 | Environment inspection, architecture and acceptance plan | Plan approved |
| 1 | Tool proposals, schemas, registry, loops, and execution experiments | All ten experiments ran |
| 2 | FastAPI, SQLAlchemy, Alembic, six built-ins, policies, mock and Ollama adapters | Initial migration applied on a fresh database |
| 3 | Manual engine, API sessions, history, SSE, cancellation and limits | Runtime and API suites, 24 mock evaluation cases |
| 4 | LangGraph engine, exact-call approval, checkpoints, and task idempotency | Separate processes and committed-receipt replay verified |
| 5 | Local MCP Python server and client, discovery and invocation of two tools | MCP integration tests and Compose discovery |
| 6 | React workspace, registry, run history, approval controls, budgets and trace inspector | Component tests, production build and local HTTP smoke |
| 7 | Repeatable evaluation, Docker packaging and CI workflow | Mock suite for both engines, container build and runtime smoke |
| 8 | Running guide, architecture, learning guides, evaluation report and 60 interview questions | Documentation and demo command review |

## Source map

- **backend/toolpilot/** contains the API, runtime, persistence, tool definitions, providers, and MCP integration.
- **backend/migrations/** creates and seeds the application database. **backend/tests/** covers permissions, approvals, recovery, API, adapters, and MCP.
- **frontend/** contains the Vite application, component tests, and production build.
- **experiments/** contains the ten learning exercises, comparison CLI, and process restart demo.
- **evaluation/** contains 24 versioned cases and the runner.
- **docs/** documents architecture, security, learning, interviews and evaluation findings.
- **Dockerfile**, **compose.yaml**, and **.github/workflows/ci.yml** package and check the application.

## Resume and maintenance

Use [Running instructions](RUNNING_INSTRUCTIONS.md) for native or Docker setup. Use [Evaluation report](docs/EVALUATION_REPORT.md) for measured behavior.

The local application targets one backend process. Ollama tool selection depends on the model and is measured separately from deterministic fixtures. The installed FastAPI dependency emits an upstream OpenTelemetry deprecation warning during tests. The GitHub Actions workflow is present and can run when pushed to a repository.

## Verification results

- Backend suite **20 passed** and frontend suite **3 passed**. Ruff, the lockfile check, fresh Alembic migration, and the production frontend build passed.
- Each engine passed **24 of 24** mock scenarios. The installed **qwen3:1.7b** model passed **8 of 12** applicable scenarios in each engine. See the report for the failure breakdown.
- The native localhost smoke test loaded the workspace and created a session. Headless Chromium verified manual multi-tool execution, SSE updates, a LangGraph approval, and run history.
- Docker Compose built and started the application, served the UI and healthy API, and completed a bundled MCP product lookup.
- Process restart exercise recorded zero writes at pause, one after approval and resume, and one after replay. The security suites observed zero unauthorized task writes.
