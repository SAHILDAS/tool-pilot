# Agent execution loop

Observe the objective and context. Ask the provider to decide. Process proposed calls in order. Feed back observations and stop when the agent answers or the runtime reaches a terminal condition. ReAct describes interleaving decisions and actions with observations. ToolPilot exposes public actions, outputs and state transitions.

The manual runtime saves a cursor through the pending queue, arguments, outcomes, and budgets. A provider can repeat a request indefinitely. Runtime checks enforce model iterations, tool calls, repeated canonical calls, active time, tokens, and configured estimated cost. Cancellation is checked around work and in the write transaction.

Try experiment 4 for search followed by calculation and experiment 5 for a one-iteration cutoff. A successful tool does not guarantee the objective succeeded. A terminated run may still offer partial results in its observations.

Interview prompt. What state would you retain if approval pauses midway through a batch, and how would you prevent an incomplete batch from reaching the provider?
