# Learning notes

| Experiment | Inspect | Question |
| --- | --- | --- |
| 1 | Raw proposal | Who invokes the function? |
| 2 | Schema and registry | Which argument properties can the handler rely on? |
| 3 | Manual loop | What changes after an observation? |
| 4 | Search feeding calculation | Why does the agent decide on the next call after observing the search? |
| 5 | Runtime cutoff | How can a run end with a partial result? |
| 6 | LangGraph routing | Which behavior belongs to both engines? |
| 7 | Paused task write | What does an approval authorize exactly? |
| 8 | Durable resume | Which records need to survive a restart? |
| 9 | MCP discovery | How does a discovered tool acquire permission? |
| 10 | Fixture evaluation | Which results would require a model to verify? |

Start with [Agentic AI fundamentals](AGENTIC_AI_FUNDAMENTALS.md) and [Function calling](FUNCTION_CALLING.md). Follow with the [execution loop](AGENT_EXECUTION_LOOP.md), [LangGraph guide](LANGGRAPH_GUIDE.md), [approval guide](HUMAN_IN_THE_LOOP.md), [MCP guide](MCP_GUIDE.md), and [tool security](TOOL_SECURITY.md).

For an optional plan-and-execute exercise, compare a fixed proposed plan with the reactive approach on changed task fixtures. Score success, tool use, and latency under equivalent provider settings. An explicit plan can clarify dependencies. Changing environment state can make individual steps obsolete.
