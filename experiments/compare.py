"""Compare direct response, manual, and LangGraph on fresh synthetic fixtures."""

import argparse
import asyncio
import json
import tempfile

from toolpilot.runtime import Runtime
from toolpilot.store import Store


async def compare(args):
    for mode in ("direct", "manual", "graph"):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            store.initialize()
            runtime = Runtime(store)
            run = runtime.create_run(
                runtime.create_session("Comparison"),
                args.objective,
                mode,
                args.provider,
                args.model,
            )
            state = await runtime.run(run)
            print(
                json.dumps(
                    {
                        key: state[key]
                        for key in (
                            "mode",
                            "provider",
                            "status",
                            "reason",
                            "result",
                            "iteration",
                            "calls",
                            "observations",
                            "active_seconds",
                            "usage",
                            "estimated_cost",
                        )
                    },
                    indent=2,
                )
            )
            store.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("objective")
    parser.add_argument("--provider", choices=("mock", "ollama"), default="mock")
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.provider == "ollama" and not args.model:
        parser.error("--model is required for Ollama")
    asyncio.run(compare(args))
