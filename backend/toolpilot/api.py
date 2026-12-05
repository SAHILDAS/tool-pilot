"""Versioned API, persisted event stream, and local application lifecycle."""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .runtime import ACTIVE, Conflict, Runtime
from .store import Store, now
from .tools import Arguments

PREFIX = "/api/v1"


class NewSession(Arguments):
    title: Annotated[str, Field(min_length=1, max_length=100)] = "New session"


class RunLimits(Arguments):
    iterations: Annotated[int, Field(ge=1, le=20)] | None = None
    tool_calls: Annotated[int, Field(ge=1, le=30)] | None = None
    seconds: Annotated[float, Field(ge=1, le=180)] | None = None
    input_cap: Annotated[int, Field(ge=1024, le=32768)] | None = None
    output_cap: Annotated[int, Field(ge=32, le=2048)] | None = None
    token_cap: Annotated[int, Field(ge=512, le=200000)] | None = None


class NewRun(Arguments):
    objective: Annotated[str, Field(min_length=1, max_length=4000)]
    mode: Literal["manual", "graph", "direct"] = "manual"
    provider: Literal["mock", "ollama"] = "mock"
    model: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    enabled: Annotated[list[str], Field(max_length=20)] | None = None
    limits: RunLimits | None = None
    cost_cap: Annotated[float, Field(gt=0, le=1000)] | None = None


class Configuration(Arguments):
    enabled: bool


class ToolInput(Arguments):
    arguments: dict


class LocalRequests:
    def __init__(self, app, origins):
        self.app = app
        self.origins = {origin.encode() for origin in origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        origin = headers.get(b"origin")
        same_origin = f"{scope['scheme']}://".encode() + headers.get(b"host", b"")
        if origin and origin != same_origin and origin not in self.origins:
            await JSONResponse({"detail": "Origin denied"}, 403)(scope, receive, send)
            return
        if scope["method"] not in {"POST", "PATCH", "PUT", "DELETE"}:
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > 16384:
                await JSONResponse({"detail": "Request exceeds 16 KiB"}, 413)(scope, receive, send)
                return
            if not message.get("more_body"):
                break

        async def replay():
            return {"type": "http.request", "body": bytes(body)}

        await self.app(scope, replay, send)


def create_app(directory=None, *, testing=False):
    @asynccontextmanager
    async def lifespan(app):
        store = Store(directory)
        store.initialize()
        runtime = Runtime(store)
        app.state.runtime = runtime
        if store.one("SELECT id FROM settings WHERE id='mcp_enabled'"):
            try:
                await runtime.connect_mcp()
            except Exception as error:  # noqa: BLE001
                logging.getLogger(__name__).warning(
                    "Stored MCP connection unavailable: %s", type(error).__name__
                )

        async def reconcile():
            while True:
                rows = store.rows(
                    "SELECT id,status FROM runs WHERE status IN ('created','running','waiting','resuming')"
                )
                for row in rows:
                    if row["status"] != "waiting" or not runtime.waiting(store.state(row["id"])):
                        runtime.launch(row["id"])
                await asyncio.sleep(0.5)

        recovery = asyncio.create_task(reconcile())
        try:
            yield
        finally:
            recovery.cancel()
            tasks = list(runtime.active.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(recovery, *tasks, return_exceptions=True)
            store.engine.dispose()

    app = FastAPI(title="ToolPilot", version="0.1.0", lifespan=lifespan)
    hosts = ["localhost", "127.0.0.1", "[::1]"]
    if testing:
        hosts.append("testserver")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    origins = os.getenv(
        "TOOLPILOT_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000",
    ).split(",")
    app.add_middleware(LocalRequests, origins=set(origins))

    def runtime():
        return app.state.runtime

    def store():
        return runtime().store

    def get_run(run_id):
        state = store().state(run_id)
        if not state:
            raise HTTPException(404, "Run not found")
        return state

    def public_run(state):
        return {
            key: value
            for key, value in state.items()
            if key not in {"context", "transcript", "seen", "queue"}
        }

    def get_session(session_id):
        session = store().one("SELECT * FROM sessions WHERE id=?", (session_id,))
        if not session:
            raise HTTPException(404, "Session not found")
        return session

    def events(run_id, cursor=0, limit=100):
        rows = store().rows(
            """SELECT id,created,kind,detail FROM execution_events
               WHERE run_id=? AND id>? ORDER BY id LIMIT ?""",
            (run_id, cursor, limit),
        )
        return [{**row, "detail": json.loads(row["detail"])} for row in rows]

    @app.get(PREFIX + "/health")
    async def health():
        return {"status": "ok", "time": now()}

    @app.get(PREFIX + "/providers")
    async def providers():
        return [
            {"id": "mock", "simulated": True, "models": ["deterministic"]},
            {
                "id": "ollama",
                "simulated": False,
                "models": [os.getenv("TOOLPILOT_OLLAMA_MODEL", "qwen3:4b")],
            },
        ]

    @app.get(PREFIX + "/providers/{provider}/models")
    async def models(provider: Literal["mock", "ollama"]):
        if provider == "mock":
            return {"models": ["deterministic"], "available": True}
        endpoint = os.getenv("TOOLPILOT_OLLAMA_URL", "http://127.0.0.1:11434")
        try:
            async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
                response = await client.get(f"{endpoint.rstrip('/')}/api/tags")
                response.raise_for_status()
                names = [
                    model["name"]
                    for model in response.json()["models"]
                    if isinstance(model.get("name"), str)
                ]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return {"models": [], "available": False}
        configured = os.getenv("TOOLPILOT_OLLAMA_MODEL")
        names.sort(key=lambda name: (name != configured, name))
        return {"models": names[:100], "available": True}

    @app.post(PREFIX + "/sessions", status_code=201)
    async def create_session(data: NewSession):
        return get_session(runtime().create_session(data.title.strip() or "New session"))

    @app.get(PREFIX + "/sessions")
    async def sessions(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
        return store().rows(
            "SELECT * FROM sessions ORDER BY created DESC LIMIT ? OFFSET ?", (limit, offset)
        )

    @app.get(PREFIX + "/sessions/{session_id}")
    async def session_detail(session_id: str):
        return {
            **get_session(session_id),
            "messages": store().rows(
                """SELECT role,content FROM (SELECT ordinal,role,content FROM messages
                   WHERE session_id=? ORDER BY ordinal DESC LIMIT 100) ORDER BY ordinal""",
                (session_id,),
            ),
        }

    @app.delete(PREFIX + "/sessions/{session_id}", status_code=204)
    async def delete_session(session_id: str):
        get_session(session_id)
        changed = store().write(
            """DELETE FROM sessions WHERE id=? AND NOT EXISTS (
               SELECT 1 FROM runs WHERE session_id=? AND status IN
               ('created','running','waiting','resuming'))""",
            (session_id, session_id),
        )
        if not changed:
            raise HTTPException(409, "Resolve the active run before deleting this session")

    @app.post(PREFIX + "/sessions/{session_id}/runs", status_code=202)
    async def create_run(session_id: str, data: NewRun):
        get_session(session_id)
        count = store().one(
            "SELECT COUNT(*) AS n FROM runs WHERE status IN ('created','running','resuming')"
        )
        if count["n"] >= 4:
            raise HTTPException(429, "Concurrent run limit reached")
        if not data.objective.strip():
            raise HTTPException(422, "Enter an objective")
        parameters = data.model_dump(exclude={"limits"})
        overrides = data.limits.model_dump(exclude_none=True) if data.limits else None
        try:
            run_id = runtime().create_run(session_id, overrides=overrides, **parameters)
        except Conflict as error:
            raise HTTPException(409, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        runtime().launch(run_id)
        return public_run(get_run(run_id))

    @app.get(PREFIX + "/runs")
    async def runs(
        session_id: str | None = None,
        status: str | None = None,
        mode: str | None = None,
        search: str | None = Query(None, max_length=100),
        limit: int = Query(50, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        rows = store().rows(
            """SELECT state FROM runs WHERE (? IS NULL OR session_id=?)
               AND (? IS NULL OR status=?) AND (? IS NULL OR json_extract(state,'$.mode')=?)
               AND (? IS NULL OR instr(lower(json_extract(state,'$.objective')), lower(?)) > 0)
               ORDER BY created DESC LIMIT ? OFFSET ?""",
            (session_id, session_id, status, status, mode, mode, search, search, limit, offset),
        )
        return [public_run(json.loads(row["state"])) for row in rows]

    @app.get(PREFIX + "/runs/{run_id}")
    async def run_detail(run_id: str):
        return public_run(get_run(run_id))

    @app.post(PREFIX + "/runs/{run_id}/cancel", status_code=202)
    async def cancel(run_id: str):
        get_run(run_id)
        runtime().cancel(run_id)
        return {"id": run_id}

    @app.get(PREFIX + "/runs/{run_id}/events")
    async def stream(run_id: str, request: Request, after: int = Query(0, ge=0)):
        get_run(run_id)
        try:
            cursor = max(after, int(request.headers.get("last-event-id", "0")))
        except ValueError as error:
            raise HTTPException(400, "Invalid event cursor") from error

        async def follow():
            nonlocal cursor
            idle = 0
            while not await request.is_disconnected():
                batch = events(run_id, cursor)
                for item in batch:
                    cursor = item["id"]
                    yield f"id: {cursor}\ndata: {json.dumps(item)}\n\n"
                    if item["kind"] == "terminal":
                        return
                state = store().state(run_id)
                if (
                    len(batch) < 100
                    and (not state or state["status"] not in ACTIVE)
                    and not events(run_id, cursor, 1)
                ):
                    return
                if idle % 40 == 0:
                    yield ": heartbeat\n\n"
                idle += 1
                await asyncio.sleep(0.25)

        return StreamingResponse(
            follow(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get(PREFIX + "/runs/{run_id}/tool-calls")
    async def tool_calls(run_id: str):
        return get_run(run_id)["observations"]

    @app.get(PREFIX + "/runs/{run_id}/export")
    async def export(run_id: str):
        state = get_run(run_id)
        safe_events = [{**item, "detail": {}} for item in events(run_id, limit=500)]
        summary = {
            key: state[key]
            for key in (
                "id",
                "mode",
                "provider",
                "status",
                "reason",
                "iteration",
                "calls",
                "active_seconds",
                "usage",
                "estimated_cost",
            )
        }
        return {"run": summary, "events": safe_events}

    @app.get(PREFIX + "/tools")
    async def tools():
        return runtime().catalog()

    @app.patch(PREFIX + "/tools/{tool_id}/configuration")
    async def configure(tool_id: str, data: Configuration):
        if tool_id not in runtime().tools:
            raise HTTPException(404, "Tool not found")
        store().write(
            "INSERT INTO tool_configuration VALUES (?,?) "
            "ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled",
            (tool_id, data.enabled),
        )
        return {"id": tool_id, "enabled": data.enabled}

    @app.post(PREFIX + "/tools/{tool_id}/validate")
    async def validate(tool_id: str, data: ToolInput):
        tool = runtime().tools.get(tool_id)
        if tool is None:
            raise HTTPException(404, "Tool not found")
        try:
            return {"arguments": tool.validate(data.arguments)}
        except ValueError as error:
            raise HTTPException(422, "Invalid tool arguments") from error

    @app.get(PREFIX + "/approvals")
    async def approvals(run_id: str):
        return [
            item["detail"]
            for item in events(run_id, limit=500)
            if item["kind"] == "approval_requested"
        ]

    @app.get(PREFIX + "/approvals/{approval_id}")
    async def approval_detail(approval_id: str):
        row = runtime().approval(approval_id)
        if row is None:
            raise HTTPException(404, "Approval not found")
        return {key: value for key, value in row.items() if key != "binding"}

    @app.post(PREFIX + "/approvals/{approval_id}/{decision}", status_code=202)
    async def decide(approval_id: str, decision: Literal["approve", "reject"]):
        try:
            run_id = runtime().decide(
                approval_id, "approved" if decision == "approve" else "rejected"
            )
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except Conflict as error:
            raise HTTPException(409, str(error)) from error
        runtime().launch(run_id)
        return {"id": run_id}

    @app.get(PREFIX + "/mcp/connections")
    async def mcp_status():
        return {
            "id": "toolpilot",
            "enabled": any(tool.category == "mcp" for tool in runtime().tools.values()),
        }

    @app.post(PREFIX + "/mcp/connections/toolpilot/connect")
    async def mcp_connect():
        try:
            await runtime().connect_mcp()
        except Exception as error:
            logging.getLogger(__name__).warning("MCP discovery failed: %s", type(error).__name__)
            raise HTTPException(503, "Bundled MCP server discovery failed") from error
        return await mcp_status()

    @app.get(PREFIX + "/mcp/connections/toolpilot/tools")
    async def mcp_tools():
        return [tool for tool in runtime().catalog() if tool["category"] == "mcp"]

    @app.post(PREFIX + "/mcp/connections/toolpilot/refresh")
    async def mcp_refresh():
        return await mcp_connect()

    @app.post(PREFIX + "/mcp/connections/toolpilot/disconnect")
    async def mcp_disconnect():
        await runtime().disconnect_mcp()
        return await mcp_status()

    frontend = Path(os.getenv("TOOLPILOT_FRONTEND_DIR", "frontend/dist"))
    if (frontend / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        async def home():
            return FileResponse(frontend / "index.html")

    return app


app = create_app()
