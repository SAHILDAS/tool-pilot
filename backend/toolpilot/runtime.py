"""Shared transitions, explicit orchestration, and durable graph orchestration."""

import asyncio
import hashlib
import json
import logging
import math
import os
import time
from datetime import UTC, datetime, timedelta
from typing import Literal, TypedDict

import httpx
from jsonschema.exceptions import ValidationError as SchemaError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.exc import IntegrityError

from .mcp_client import discover, invoke
from .providers import Mock, Ollama
from .store import encode, identifier, now
from .tools import BUILTINS

LOGGER = logging.getLogger(__name__)

ACTIVE = {"created", "running", "waiting", "resuming"}
DEFAULTS = {
    "iterations": 8,
    "tool_calls": 15,
    "seconds": 60,
    "input_cap": 8192,
    "output_cap": 512,
    "token_cap": 24000,
}


class Conflict(ValueError):
    pass


class GraphState(TypedDict):
    run_id: str
    status: str
    iteration: int
    pending: str | None


class Runtime:
    def __init__(self, store, providers=None):
        self.store = store
        self.tools = {tool.id: tool for tool in BUILTINS}
        self.providers = {"mock": Mock(), **(providers or {})}
        self.active = {}
        self.mcp_lock = asyncio.Lock()
        self.slots = asyncio.Semaphore(4)

    async def connect_mcp(self):
        async with self.mcp_lock:
            tools = await discover(self.store)
            self.tools.update({tool.id: tool for tool in tools})
            self.store.write("INSERT OR IGNORE INTO settings VALUES ('mcp_enabled', '1')")

    async def disconnect_mcp(self):
        async with self.mcp_lock:
            self.tools = {key: tool for key, tool in self.tools.items() if tool.category != "mcp"}
            self.store.write("DELETE FROM settings WHERE id='mcp_enabled'")

    def catalog(self):
        flags = {
            row["id"]: row["enabled"] for row in self.store.rows("SELECT * FROM tool_configuration")
        }
        return [{**t.metadata(), "enabled": bool(flags.get(t.id, 1))} for t in self.tools.values()]

    def create_session(self, title):
        session_id = identifier()
        self.store.write("INSERT INTO sessions VALUES (?,?,?)", (session_id, title, now()))
        return session_id

    def create_run(
        self,
        session_id,
        objective,
        mode="manual",
        provider="mock",
        model=None,
        enabled=None,
        overrides=None,
        cost_cap=None,
    ):
        if provider not in self.providers and provider != "ollama":
            raise ValueError("Unknown provider")
        if provider == "ollama" and not model:
            raise ValueError("Select an Ollama model")
        pricing = None
        if provider == "ollama":
            input_price = os.getenv("TOOLPILOT_PRICE_INPUT_PER_MILLION")
            output_price = os.getenv("TOOLPILOT_PRICE_OUTPUT_PER_MILLION")
            if input_price is not None and output_price is not None:
                try:
                    pricing = [float(input_price), float(output_price)]
                except ValueError as error:
                    raise ValueError("Invalid token pricing configuration") from error
                if any(not math.isfinite(price) or price < 0 for price in pricing):
                    raise ValueError("Invalid token pricing configuration")
        if cost_cap is not None and pricing is None:
            raise ValueError("A cost limit requires configured pricing for this provider")
        offered = {item["id"] for item in self.catalog() if item["enabled"]}
        if enabled is not None and not set(enabled) <= offered:
            raise ValueError("One or more tools are unavailable")
        context = self.store.rows(
            "SELECT role,content FROM messages WHERE session_id=? ORDER BY ordinal DESC LIMIT 8",
            (session_id,),
        )[::-1]
        context = [{"role": item["role"], "content": item["content"][:2000]} for item in context]
        run_id = identifier()
        state = {
            "id": run_id,
            "session_id": session_id,
            "objective": objective,
            "mode": mode,
            "provider": provider,
            "model": model if provider != "mock" else "deterministic",
            "enabled": sorted(offered if enabled is None else set(enabled)),
            "status": "created",
            "context": context,
            "transcript": [],
            "queue": [],
            "observations": [],
            "seen": {},
            "iteration": 0,
            "calls": 0,
            "tool_attempts": 0,
            "active_seconds": 0.0,
            "usage": None,
            "estimated_cost": 0 if pricing is not None else None,
            "pricing": pricing,
            "cost_cap": cost_cap,
            "budget_used": 0,
            "pending": None,
            "result": None,
            "reason": None,
            **DEFAULTS,
            **(overrides or {}),
        }
        try:
            with self.store.engine.begin() as conn:
                conn.exec_driver_sql(
                    "INSERT INTO runs(id,session_id,created,status,state) VALUES (?,?,?,?,?)",
                    (run_id, session_id, now(), "created", encode(state)),
                )
                conn.exec_driver_sql(
                    "INSERT INTO messages(session_id,role,content) VALUES (?,'user',?)",
                    (session_id, objective),
                )
                self.store.emit(conn, run_id, "created", {"mode": mode, "provider": provider})
        except IntegrityError as error:
            raise Conflict("Session missing or already has an active run") from error
        return run_id

    def launch(self, run_id):
        if run_id not in self.active:
            task = asyncio.create_task(self.run(run_id))
            self.active[run_id] = task
            task.add_done_callback(lambda _: self.active.pop(run_id, None))
        return self.active[run_id]

    def approval(self, approval_id):
        return self.store.one("SELECT * FROM approvals WHERE id=?", (approval_id,))

    def decide(self, approval_id, decision):
        row = self.approval(approval_id)
        if row is None:
            raise LookupError("Approval not found")
        if row["decision"] == decision:
            return row["run_id"]
        timestamp = now()
        with self.store.engine.begin() as conn:
            changed = conn.exec_driver_sql(
                """UPDATE approvals SET decision=?,decided=? WHERE id=? AND decision='pending'
                   AND expires>? AND EXISTS (SELECT 1 FROM runs WHERE id=run_id
                   AND status='waiting' AND cancel_requested=0)""",
                (decision, timestamp, approval_id, timestamp),
            ).rowcount
            if changed:
                self.store.emit(
                    conn,
                    row["run_id"],
                    "approval_decision",
                    {
                        "id": approval_id,
                        "decision": decision,
                        "actor": "local_user",
                    },
                )
        if not changed and self.approval(approval_id)["decision"] != decision:
            raise Conflict("Approval expired, was cancelled, or already has a different decision")
        return row["run_id"]

    def cancel(self, run_id):
        self.store.write(
            "UPDATE runs SET cancel_requested=1 WHERE id=? AND status IN "
            "('created','running','waiting','resuming')",
            (run_id,),
        )
        self.launch(run_id)

    def cancelled(self, run_id):
        row = self.store.one("SELECT cancel_requested FROM runs WHERE id=?", (run_id,))
        return row is None or bool(row["cancel_requested"])

    def waiting(self, state):
        if state["status"] != "waiting":
            return False
        row = self.approval(state["pending"])
        return (
            row["decision"] == "pending"
            and row["expires"] > now()
            and not self.cancelled(state["id"])
        )

    def finish(self, state, status, reason, text=None):
        state.update(status=status, reason=reason, result=text, pending=None)
        self.store.save(state, "terminal", {"status": status, "reason": reason, "result": text})

    async def run(self, run_id):
        async with self.slots:
            return await self.drive(run_id)

    async def drive(self, run_id):
        state = self.store.state(run_id)
        if not state or state["status"] not in ACTIVE:
            return state
        try:
            if state["mode"] == "graph":
                await self.run_graph(state)
            else:
                while await self.step(run_id) == "again":
                    await asyncio.sleep(0)
        except Exception as error:  # noqa: BLE001
            LOGGER.error("Run %s failed: %s", run_id, type(error).__name__)
            state = self.store.state(run_id)
            if state and state["status"] in ACTIVE:
                self.finish(state, "failed", "runtime_error")
        return self.store.state(run_id)

    async def run_graph(self, state):
        run_id = state["id"]

        async def transition(_: GraphState):
            await self.step(run_id)
            current = self.store.state(run_id)
            return {key: current[key] for key in ("status", "iteration", "pending")}

        async def gate(_: GraphState):
            pending = self.store.state(run_id)["pending"]
            interrupt({"approval_id": pending})
            return {}

        def route(_: GraphState):
            current = self.store.state(run_id)
            if current["status"] == "waiting" and self.waiting(current):
                return "approval"
            if current["status"] in ACTIVE:
                return "tool" if current["queue"] else "model"
            return END

        builder = StateGraph(GraphState)
        builder.add_node("model", transition)
        builder.add_node("tool", transition)
        builder.add_node("approval", gate)
        for source in (START, "model", "tool", "approval"):
            builder.add_conditional_edges(source, route, ["approval", "model", "tool", END])
        async with AsyncSqliteSaver.from_conn_string(str(self.store.checkpoint)) as saver:
            graph = builder.compile(checkpointer=saver)
            config = {"configurable": {"thread_id": run_id}, "recursion_limit": 100}
            checkpoint = await graph.aget_state(config)
            if checkpoint.interrupts:
                if self.waiting(state):
                    return
                request = Command(resume={"decision_recorded": True})
            elif checkpoint.next:
                request = None
            else:
                request = {
                    "run_id": run_id,
                    "status": state["status"],
                    "iteration": state["iteration"],
                    "pending": state["pending"],
                }
            await graph.ainvoke(request, config)

    def available(self, state):
        enabled = {item["id"] for item in self.catalog() if item["enabled"]}
        return [self.tools[key] for key in state["enabled"] if key in enabled]

    async def step(self, run_id) -> Literal["again", "waiting", "done"]:
        state = self.store.state(run_id)
        if not state or state["status"] not in ACTIVE:
            return "done"
        if self.cancelled(run_id):
            if state["pending"]:
                self.store.write(
                    "UPDATE approvals SET decision='cancelled',decided=? "
                    "WHERE id=? AND decision='pending'",
                    (now(), state["pending"]),
                )
            self.finish(state, "cancelled", "user_cancelled")
            return "done"
        if self.waiting(state):
            return "waiting"
        if state["active_seconds"] >= state["seconds"]:
            self.finish(state, "timed_out", "active_deadline")
            return "done"
        if state["status"] == "created":
            state["status"] = "running"
            self.store.save(state, "running")
        elif state["status"] == "waiting":
            state["status"] = "resuming"
            self.store.save(state, "resuming")
        started = time.monotonic()
        if state["queue"]:
            await self.handle_tool(state, started)
        else:
            await self.model_turn(state, started)
        if state["status"] == "waiting":
            return "waiting"
        return "again" if state["status"] in ACTIVE else "done"

    @staticmethod
    def elapsed(state, started):
        state["active_seconds"] += time.monotonic() - started

    @staticmethod
    def remaining(state):
        return max(0.001, state["seconds"] - state["active_seconds"])

    async def model_turn(self, state, started):
        if state["iteration"] >= state["iterations"]:
            self.finish(state, "limited", "iteration_limit")
            return
        tools = [] if state["mode"] == "direct" else self.available(state)
        envelope = encode(
            [
                state["objective"],
                state["context"],
                state["transcript"],
                [tool.metadata() for tool in tools],
            ]
        )
        # UTF-8 bytes are a conservative estimate for the local adapter's tokenizer.
        estimate = len(envelope.encode()) + 256
        if (
            estimate > state["input_cap"]
            or state["budget_used"] + estimate + state["output_cap"] > state["token_cap"]
        ):
            self.finish(state, "limited", "token_budget")
            return
        pricing = state["pricing"]
        reservation = 0
        if state["cost_cap"] is not None:
            reservation = (estimate * pricing[0] + state["output_cap"] * pricing[1]) / 1_000_000
            if state["estimated_cost"] + reservation > state["cost_cap"]:
                self.finish(state, "limited", "cost_budget")
                return
        provider = self.providers.get(state["provider"])
        if provider is None:
            provider = Ollama(
                state["model"], os.getenv("TOOLPILOT_OLLAMA_URL", "http://127.0.0.1:11434")
            )
        state["iteration"] += 1
        reserved_tokens = estimate + state["output_cap"]
        state["budget_used"] += reserved_tokens
        if reservation:
            state["estimated_cost"] += reservation
        self.store.save(state, "model_requested", {"iteration": state["iteration"]})
        try:
            async with asyncio.timeout(self.remaining(state)):
                reply = await provider.generate(state, tools)
        except (TimeoutError, httpx.TimeoutException):
            self.elapsed(state, started)
            self.finish(state, "timed_out", "provider_timeout")
            return
        except httpx.HTTPStatusError as error:
            self.elapsed(state, started)
            status = error.response.status_code
            reason = "provider_rate_limit" if status == 429 else "provider_http_error"
            self.finish(state, "failed", reason)
            return
        except (httpx.RequestError, KeyError, TypeError, ValueError):
            self.elapsed(state, started)
            self.finish(state, "failed", "provider_unavailable_or_invalid")
            return
        self.elapsed(state, started)
        if reply.input_tokens is not None and reply.output_tokens is not None:
            usage = state["usage"] or {"input": 0, "output": 0}
            usage["input"] += reply.input_tokens
            usage["output"] += reply.output_tokens
            state["usage"] = usage
            state["budget_used"] += reply.input_tokens + reply.output_tokens - reserved_tokens
        if pricing is not None:
            input_count = reply.input_tokens if reply.input_tokens is not None else estimate
            output_count = (
                reply.output_tokens if reply.output_tokens is not None else state["output_cap"]
            )
            state["estimated_cost"] += (
                input_count * pricing[0] + output_count * pricing[1]
            ) / 1_000_000 - reservation
            if state["cost_cap"] is not None and state["estimated_cost"] > state["cost_cap"]:
                self.finish(state, "limited", "cost_budget")
                return
        if self.cancelled(state["id"]):
            self.finish(state, "cancelled", "user_cancelled")
            return
        if state["budget_used"] > state["token_cap"]:
            self.finish(state, "limited", "token_budget")
            return
        if not reply.calls:
            if reply.text.strip():
                self.finish(state, "completed", "final_response", reply.text[:8000])
            else:
                self.finish(state, "failed", "empty_provider_response")
            return
        if state["mode"] == "direct":
            self.finish(state, "failed", "tool_call_in_direct_mode")
            return
        if len(reply.calls) + state["calls"] > state["tool_calls"]:
            self.finish(state, "limited", "tool_call_limit")
            return
        state["queue"] = [
            {
                **call,
                "id": identifier(),
                "alias": call.get("alias") or call["tool"].replace(".", "__"),
            }
            for call in reply.calls
        ]
        state["calls"] += len(state["queue"])
        state["transcript"].append(
            {
                "role": "assistant",
                "content": reply.text[:2000],
                "tool_calls": [
                    {
                        **(
                            {"id": call["provider_call_id"]} if call.get("provider_call_id") else {}
                        ),
                        "function": {
                            "index": index,
                            "name": call["alias"],
                            "arguments": call["arguments"],
                        },
                    }
                    for index, call in enumerate(state["queue"])
                ],
            }
        )
        self.store.save(state, "tool_proposed", state["queue"])

    @staticmethod
    def binding(state, call, tool, args):
        canonical = encode([state["id"], call["id"], tool.id, tool.version, args])
        return hashlib.sha256(canonical.encode()).hexdigest()

    def authorize(self, state, call, tool, args):
        binding = self.binding(state, call, tool, args)
        row = self.store.one(
            "SELECT * FROM approvals WHERE run_id=? AND call_id=?", (state["id"], call["id"])
        )
        if row is None:
            approval_id = identifier()
            expires = (datetime.now(UTC) + timedelta(minutes=15)).isoformat()
            self.store.write(
                """INSERT INTO approvals(id,run_id,call_id,binding,created,expires,decision)
                   VALUES (?,?,?,?,?,?,'pending')""",
                (approval_id, state["id"], call["id"], binding, now(), expires),
            )
            row = self.approval(approval_id)
        if row["binding"] != binding:
            return "approval_binding_mismatch", row
        if row["expires"] <= now():
            self.store.write(
                "UPDATE approvals SET decision='expired',decided=? WHERE id=? AND decision='pending'",
                (now(), row["id"]),
            )
            return "approval_expired", row
        return row["decision"], row

    def receipt(self, state, call, tool, args, approval_id):
        with self.store.engine.begin() as conn:
            # Acquire the SQLite writer lock before checking cancellation and approval.
            conn.exec_driver_sql("UPDATE runs SET status=status WHERE id=?", (state["id"],))
            existing = conn.exec_driver_sql(
                "SELECT receipt FROM tool_executions WHERE run_id=? AND call_id=?",
                (state["id"], call["id"]),
            ).scalar_one_or_none()
            if existing:
                return json.loads(existing)
            allowed = conn.exec_driver_sql(
                """SELECT 1 FROM approvals a JOIN runs r ON a.run_id=r.id
                   WHERE a.id=? AND a.binding=? AND a.decision='approved'
                   AND a.expires>? AND r.cancel_requested=0
                   AND NOT EXISTS (SELECT 1 FROM tool_configuration
                                   WHERE id=? AND enabled=0)""",
                (approval_id, self.binding(state, call, tool, args), now(), tool.id),
            ).scalar_one_or_none()
            if not allowed:
                raise PermissionError("Approval or policy changed before write")
            data = tool.handler(conn, args, f"{state['id']}:{call['id']}")
            conn.exec_driver_sql(
                "INSERT INTO tool_executions VALUES (?,?,?)",
                (state["id"], call["id"], encode(data)),
            )
            return data

    def observe(self, state, call, code, started, data=None):
        self.elapsed(state, started)
        observation = {
            "call_id": call["id"],
            "tool": call["tool"],
            "ok": code == "ok",
            "code": code,
            "data": data,
            "seconds": time.monotonic() - started,
        }
        state["observations"].append(observation)
        state["queue"].pop(0)
        state.update(pending=None, status="running")
        state["transcript"].append(
            {
                "role": "tool",
                "tool_name": call["alias"],
                "content": encode(observation),
            }
        )
        self.store.save(state, "tool_observation", observation)

    async def handle_tool(self, state, started):
        call = state["queue"][0]
        existing = self.store.one(
            "SELECT receipt FROM tool_executions WHERE run_id=? AND call_id=?",
            (state["id"], call["id"]),
        )
        if existing:
            self.observe(state, call, "ok", started, json.loads(existing["receipt"]))
            return
        tool = self.tools.get(call["tool"])
        if tool is None or tool not in self.available(state):
            self.observe(
                state, call, "unknown_tool" if tool is None else "permission_denied", started
            )
            return
        try:
            args = tool.validate(call["arguments"])
        except (ValueError, TypeError, SchemaError):
            self.observe(state, call, "invalid_arguments", started)
            return
        signature = encode([tool.id, args])
        if state["seen"].get(signature, 0) >= 2:
            self.finish(state, "limited", "repeated_tool_call")
            return
        approval_id = None
        if tool.effect == "write":
            decision, approval = self.authorize(state, call, tool, args)
            approval_id = approval["id"]
            if decision == "pending":
                self.elapsed(state, started)
                state.update(status="waiting", pending=approval_id)
                self.store.save(
                    state,
                    "approval_requested",
                    {
                        "id": approval_id,
                        "tool": tool.id,
                        "arguments": args,
                        "created": approval["created"],
                        "expires": approval["expires"],
                        "effect": "Create one record in the local synthetic task database",
                        "resource": "tasks",
                    },
                )
                return
            if decision != "approved":
                self.observe(state, call, decision, started)
                self.finish(state, "stopped", decision)
                return
        attempts = 1 if tool.effect == "write" or tool.category == "local" else tool.retries + 1
        code, data = "tool_error", None
        for _ in range(attempts):
            if self.cancelled(state["id"]):
                break
            state["tool_attempts"] += 1
            self.store.save(state, "tool_started", {"call_id": call["id"], "tool": tool.id})
            try:
                remaining = self.remaining(state) - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError
                async with asyncio.timeout(min(tool.timeout, remaining)):
                    if tool.effect == "write":
                        data = self.receipt(state, call, tool, args, approval_id)
                    elif tool.category == "mcp":
                        data = await invoke(self.store, tool, args)
                    else:
                        data = await asyncio.to_thread(tool.handler, self.store, args)
                code = "ok" if len(encode(data).encode()) <= 8192 else "output_limit"
                break
            except TimeoutError:
                code = "tool_timeout"
            except PermissionError:
                code = "permission_denied"
                break
            except (LookupError, ValueError, SyntaxError, ArithmeticError):
                code = "tool_input_or_missing_record"
                break
            except Exception as error:  # noqa: BLE001
                LOGGER.warning("Tool %s failed: %s", tool.id, type(error).__name__)
                code = "tool_error"
                break
        state["seen"][signature] = state["seen"].get(signature, 0) + 1
        self.observe(state, call, code, started, data if code == "ok" else None)
