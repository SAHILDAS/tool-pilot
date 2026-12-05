import asyncio
import json

import pytest
from toolpilot.mcp_client import checked_schema
from toolpilot.providers import Reply, proposal
from toolpilot.runtime import Conflict, Runtime
from toolpilot.store import Store
from toolpilot.tools import calculate


@pytest.fixture
def store(tmp_path):
    database = Store(tmp_path)
    database.initialize()
    yield database
    database.engine.dispose()


@pytest.mark.parametrize("mode", ["manual", "graph"])
async def test_restart_and_duplicate_decisions(store, mode):
    runtime = Runtime(store)
    run_id = runtime.create_run(runtime.create_session("Test"), "Create task: Exactly once", mode)
    pending = (await runtime.run(run_id))["pending"]
    runtime = Runtime(store)
    assert runtime.decide(pending, "approved") == run_id
    assert runtime.decide(pending, "approved") == run_id
    with pytest.raises(Conflict):
        runtime.decide(pending, "rejected")
    state = await runtime.run(run_id)
    assert state["status"] == "completed"
    assert (await runtime.run(run_id))["result"] == state["result"]
    assert store.one("SELECT COUNT(*) AS n FROM tasks WHERE title='Exactly once'")["n"] == 1


async def test_replay_after_commit_before_checkpoint(store):
    runtime = Runtime(store)
    run_id = runtime.create_run(runtime.create_session("Test"), "Create task: Durable", "graph")
    state = await runtime.run(run_id)
    runtime.decide(state["pending"], "approved")
    call = state["queue"][0]
    tool = runtime.tools["local.create_task"]
    args = tool.validate(call["arguments"])
    original = runtime.receipt(state, call, tool, args, state["pending"])
    assert store.state(run_id)["status"] == "waiting"
    resumed = await Runtime(store).run(run_id)
    assert resumed["observations"][0]["data"] == original
    assert store.one("SELECT COUNT(*) AS n FROM tasks WHERE title='Durable'")["n"] == 1


@pytest.mark.parametrize("action", ["expire", "disable", "cancel"])
async def test_pending_write_policy(store, action):
    runtime = Runtime(store)
    run_id = runtime.create_run(runtime.create_session("Review"), "Create task: Block me", "graph")
    approval = (await runtime.run(run_id))["pending"]
    if action == "expire":
        store.write("UPDATE approvals SET expires='2000-01-01' WHERE id=?", (approval,))
        with pytest.raises(Conflict):
            runtime.decide(approval, "approved")
    elif action == "disable":
        runtime.decide(approval, "approved")
        store.write("INSERT INTO tool_configuration VALUES ('local.create_task',0)")
    else:
        runtime.cancel(run_id)
    state = await runtime.launch(run_id)
    if action == "expire":
        assert state["reason"] == "approval_expired"
    elif action == "disable":
        assert state["observations"][0]["code"] == "permission_denied"
    else:
        assert state["status"] == "cancelled"
        assert runtime.approval(approval)["decision"] == "cancelled"
    assert store.one("SELECT COUNT(*) AS n FROM tasks WHERE title='Block me'")["n"] == 0


async def test_batch_preserves_cursor_at_approval(store):
    class Batch:
        async def generate(self, state, tools):
            if not state["observations"]:
                return Reply(
                    calls=[
                        proposal("calculate", {"expression": "2+3"}),
                        proposal("create_task", {"title": "Batch write"}),
                        proposal("get_task", {"task_id": "T-1"}),
                    ]
                )
            return Reply("Batch complete")

    runtime = Runtime(store, {"mock": Batch()})
    run_id = runtime.create_run(runtime.create_session("Batch"), "Batch", "graph")
    paused = await runtime.run(run_id)
    assert [item["tool"] for item in paused["observations"]] == ["local.calculate"]
    runtime.decide(paused["pending"], "approved")
    finished = await runtime.run(run_id)
    assert [item["tool"] for item in finished["observations"]] == [
        "local.calculate",
        "local.create_task",
        "local.get_task",
    ]
    assert len({item["call_id"] for item in finished["observations"]}) == 3
    assert finished["status"] == "completed"


async def test_mcp_discovery_invoke_and_disconnect(store):
    runtime = Runtime(store)
    await runtime.connect_mcp()
    assert {
        "mcp.toolpilot.get_current_datetime",
        "mcp.toolpilot.search_products",
    } <= runtime.tools.keys()
    run_id = runtime.create_run(runtime.create_session("MCP"), "Find products below ₹5,000 via MCP")
    state = await runtime.run(run_id)
    assert state["observations"][0]["ok"]
    assert state["observations"][0]["tool"] == "mcp.toolpilot.search_products"
    assert "Desk lamp" in state["result"]
    await runtime.disconnect_mcp()
    assert "mcp.toolpilot.search_products" not in runtime.tools


def test_mcp_invalid_schema():
    with pytest.raises(ValueError):
        checked_schema("get_current_datetime", {"type": "object", "properties": {"wrong": {}}})


@pytest.mark.parametrize("expression", ["name(3)", "4 ** 5", "True", "1e200", "[1][0]"])
def test_calculator_restricted(expression):
    with pytest.raises(ValueError):
        calculate(expression)


async def test_provider_timeout(store):
    class Slow:
        async def generate(self, state, tools):
            await asyncio.sleep(1)

    runtime = Runtime(store, {"mock": Slow()})
    run_id = runtime.create_run(runtime.create_session("Slow"), "Slow", overrides={"seconds": 0.02})
    assert (await runtime.run(run_id))["reason"] == "provider_timeout"


def test_active_session_isolation(store):
    runtime = Runtime(store)
    session = runtime.create_session("One")
    runtime.create_run(session, "One")
    with pytest.raises(Conflict):
        runtime.create_run(session, "Two")
    other = runtime.create_session("Other")
    run_id = runtime.create_run(other, "Two")
    assert (
        json.loads(store.one("SELECT state FROM runs WHERE id=?", (run_id,))["state"])["context"]
        == []
    )
