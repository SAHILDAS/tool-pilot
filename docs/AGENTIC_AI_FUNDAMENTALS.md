# Agentic AI fundamentals

An agent can observe a result, choose another action, and continue toward an objective. Its runtime decides which actions it can take. Autonomy depends on how much discretion it gets over the next action, tools, and execution time.

Traditional automation follows fixed branches. Rule-based chatbots follow intent rules. An LLM generator chooses text, and RAG supplies retrieved context. A deterministic AI workflow fixes the steps ahead of time. A reactive agent chooses each step as observations arrive. A planning agent can generate and revise a plan. A multi-agent system coordinates independently acting agents.

ToolPilot is a stateful example with one reactive agent. A goal such as totaling task estimates produces a search, an observation containing data, and a new calculation request. The mock follows scripted branches. Ollama can propose calls using a real model.

Try experiments 3 and 4. Compare the one-call transcript with the dependent two-call transcript. Changing the data should change the calculator input. Counting model messages alone tells you little about an agent's ability to act on its environment.

Interview prompt. Where does autonomy reside if the model can propose a write but policy and a human determine whether it happens?
