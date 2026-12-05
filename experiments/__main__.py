"""Ten small, runnable demonstrations of ToolPilot's agent fundamentals."""

import argparse
import asyncio
import json
import tempfile

from toolpilot.providers import Mock
from toolpilot.runtime import Runtime
from toolpilot.store import Store
from toolpilot.tools import BUILTINS


async def demonstrate(number, decision):
    with tempfile.TemporaryDirectory() as folder:
        store = Store(folder)
        store.initialize()
        runtime = Runtime(store)
        if number == 1:
            reply = await Mock().generate(
                {"objective": "Calculate 2+3", "observations": []}, BUILTINS
            )
            print(json.dumps(reply.calls, indent=2))
        elif number == 2:
            calculator = runtime.tools["local.calculate"]
            print(json.dumps(calculator.metadata(), indent=2))
            print(calculator.handler(store, calculator.validate({"expression": "2+3"})))
        elif number == 10:
            from evaluation.__main__ import execute

            report = await execute(
                argparse.Namespace(
                    provider="mock",
                    model=None,
                    mode="both",
                    persist=False,
                )
            )
            for mode, run in report["runs"].items():
                print(mode, run["metrics"]["task_success"])
        else:
            objectives = {
                3: "Find pending tasks",
                4: "Total pending high-priority tasks in hours",
                5: "Calculate 2+3",
                6: "Total pending high-priority tasks in hours",
                7: "Create task: Approval demo",
                8: "Create task: Restart demo",
                9: "Find products below ₹5,000 using MCP",
            }
            if number == 9:
                await runtime.connect_mcp()
                print(
                    "Discovered",
                    [item["id"] for item in runtime.catalog() if item["category"] == "mcp"],
                )
            run_id = runtime.create_run(
                runtime.create_session("Experiment"),
                objectives[number],
                "graph" if number in (6, 7, 8) else "manual",
                overrides={"iterations": 1} if number == 5 else None,
            )
            state = await runtime.run(run_id)
            if state["pending"]:
                print(f"Paused for approval {state['pending']}")
                if number == 8:
                    store.engine.dispose()
                    store = Store(folder)
                    runtime = Runtime(store)
                runtime.decide(state["pending"], decision)
                state = await runtime.run(run_id)
            for row in store.rows(
                "SELECT kind,detail FROM execution_events WHERE run_id=? ORDER BY id", (run_id,)
            ):
                print(row["kind"], row["detail"])
            print("Final status", state["status"])
        store.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int, choices=range(1, 11))
    parser.add_argument("--decision", choices=("approved", "rejected"), default="approved")
    args = parser.parse_args()
    asyncio.run(demonstrate(args.number, args.decision))
