# ToolPilot

Project 06 of the 90-Day AI Engineering Challenge. ToolPilot is a local agent workspace that demonstrates tool calling, manual and LangGraph execution, human approval, durable state, MCP integration, and agent evaluation.

1. Create a session and submit **Total my pending high-priority tasks in hours**. Inspect how the task search feeds the calculator.
2. Switch to LangGraph and submit **Create task: Review the launch checklist**. Inspect the proposed arguments before deciding.
3. Connect the bundled MCP server under **Tool registry**, then ask **Find products below ₹5,000 via MCP**.
4. Open **Run history** to inspect and export the trace.

The default provider simulates model decisions and requires no API credentials. Ollama can drive tool selection with a compatible installed model. ToolPilot uses synthetic data and runs as a local single-user application.

## Quick start

```bash
uv sync --locked --python 3.12
npm --prefix frontend ci
npm --prefix frontend run build
uv run --locked alembic upgrade head
uv run --locked uvicorn toolpilot.api:app --host 127.0.0.1 --port 8000
```

Open [ToolPilot](http://127.0.0.1:8000) or the [OpenAPI explorer](http://127.0.0.1:8000/docs).

| Resource | Contents |
| --- | --- |
| [Running instructions](RUNNING_INSTRUCTIONS.md) | Native setup, Docker, experiments, evaluation, and troubleshooting |
| [Architecture](docs/ARCHITECTURE.md) | Runtime, storage, and API data flow |
| [Learning notes](docs/LEARNING_NOTES.md) | Ten exercises and a reading path |
| [Evaluation report](docs/EVALUATION_REPORT.md) | Observed outcomes and their interpretation |
| [Interview questions](docs/INTERVIEW_QUESTIONS.md) | 60 questions with answer prompts |
| [Project status](PROJECT_STATUS.md) | Verification results and known limits |
