# Running ToolPilot

Run commands from the repository root. Use Python 3.12, uv, and Node 24 with npm. With NVM, activate the installed Node version using **nvm use 24**.

## Native setup and startup

```bash
uv sync --locked --python 3.12
source .venv/bin/activate
npm --prefix frontend ci
alembic upgrade head
npm --prefix frontend run build
uvicorn toolpilot.api:app --host 127.0.0.1 --port 8000
```

SQLite files and deterministic seeds live under **.toolpilot/** by default. Export **TOOLPILOT_DATA_DIR** before running migrations to use a dedicated directory. Keep the application and checkpoint files together when retaining runs. For backend settings in a local dotenv file, copy **.env.example** and start Uvicorn with **--env-file .env**.

For frontend development, leave the backend running and start Vite in a second terminal.

```bash
npm --prefix frontend run dev
```

Open [the built UI](http://127.0.0.1:8000), [Vite](http://127.0.0.1:5173), or the [API explorer](http://127.0.0.1:8000/docs).

## Providers

The default **Mock · simulated** provider follows scripted patterns and uses synthetic data. No account or model download is needed.

To use an existing local model, list tags with **ollama list** and start **ollama serve** if needed. In the app, choose **Ollama** and enter a compatible installed tag. The suggested trial tag is **qwen3:4b**. Set **TOOLPILOT_OLLAMA_URL** for a trusted Ollama endpoint. An API run can include **cost_cap** when both per-million-token prices are configured. Estimates use the currency of those prices. Hosted API adapters are optional extensions.

## MCP and experiments

Connect **ToolPilot MCP** in the registry and ask **Find products below ₹5,000 via MCP**. The client spawns the fixed stdio server for discovery and calls, then closes the child process.

```bash
uv run --locked python -m experiments 9
uv run --locked python -m toolpilot.mcp_server
```

The second command is the entry point for external trusted stdio clients. Configure the same ToolPilot data directory and migrate it first. The server reads JSON-RPC from stdin and writes protocol messages to stdout.

```bash
uv run --locked python -m experiments 1
uv run --locked python -m experiments 7 --decision rejected
uv run --locked python -m experiments 8
uv run --locked python -m experiments.compare "Total pending high-priority tasks in hours"
```

To demonstrate a process restart, copy the printed run ID into the second command. Repeat resume to verify the write count remains one.

```bash
uv run --locked python -m experiments.restart .toolpilot/restart-demo pause
uv run --locked python -m experiments.restart .toolpilot/restart-demo resume RUN_ID
```

## Tests and evaluation

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
npm --prefix frontend test
npm --prefix frontend run build
uv run --locked python -m evaluation --output .toolpilot/evaluation.json --persist
uv run --locked python -m evaluation --provider ollama --model YOUR_INSTALLED_TAG
```

Create the output directory before passing a report path there. Evaluation cases get independent temporary databases. **--persist** additionally saves the report to the application database.

## Docker

Stop the native backend first if it owns port 8000.

```bash
docker compose config --quiet
docker compose up --build --wait
docker compose down
```

Compose publishes the service on loopback. The named volume retains history. The default container demo uses the mock.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| npm is unavailable | Verify the active Node 24 installation. |
| Backend root returns 404 | Build the frontend first, or open the Vite development port. |
| Ollama requests fail | Verify the daemon, model tag, and tool-calling support. |
| MCP products are missing | Connect the bundled server and check that the tool is enabled. |
| Approval cannot resume | Check its deadline, decision, cancellation, and current tool policy in the trace. |
| Async tests hang in a restricted runner | Run the suite in a shell that permits local socket wake-ups and subprocess communication. |
| Docker daemon access is denied | Use the native path or a runner with daemon access. |
