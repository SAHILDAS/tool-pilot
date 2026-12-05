"""Drive one approval across separate Python processes."""

import argparse
import asyncio
import json

from toolpilot.runtime import Runtime
from toolpilot.store import Store


async def execute(args):
    store = Store(args.directory)
    store.initialize()
    runtime = Runtime(store)
    if args.action == "pause":
        run_id = runtime.create_run(
            runtime.create_session("Restart"), "Create task: Process restart demo", "graph"
        )
    else:
        run_id = args.run_id
        state = store.state(run_id)
        if not state:
            raise SystemExit("Run not found")
        if state["status"] == "waiting":
            runtime.decide(state["pending"], "approved")
    state = await runtime.run(run_id)
    writes = store.one(
        "SELECT COUNT(*) AS n FROM tasks WHERE operation_key LIKE ?", (run_id + ":%",)
    )["n"]
    print(
        json.dumps(
            {
                "run_id": run_id,
                "status": state["status"],
                "pending": state["pending"],
                "writes": writes,
            }
        )
    )
    store.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("action", choices=["pause", "resume"])
    parser.add_argument("run_id", nargs="?")
    asyncio.run(execute(parser.parse_args()))
