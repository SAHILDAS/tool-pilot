# LangGraph guide

LangGraph models orchestration with nodes and edges. ToolPilot uses a typed StateGraph with START, END, conditional edges, model and tool nodes, and an approval node. Checkpointed state contains the run ID, status, iteration and pending approval. The shared runtime owns the canonical transcript and call queue. Reducers specify how multiple graph updates merge. This sequential graph uses overwrite semantics for its scalar fields.

LangChain Core supplies common interface types. A direct provider adapter handles provider messages. A manual loop expresses orchestration in Python. LangGraph adds scheduling, checkpoints and interrupts around the same decisions.

The lockfile pins LangGraph 1.2.25 and the SQLite checkpointer 3.1.3. ToolPilot uses the run ID as the thread ID. The LangGraph approval node re-enters when resumed. The code avoids writes before calling interrupt, and resumes the same graph after saving the decision using Command with the resume parameter.

Compare experiments 4 and 6, then run the process restart demo. Interview prompt. What happens when a write commits after resumption and the process dies before the next graph checkpoint?

[Official persistence guide](https://docs.langchain.com/oss/python/langgraph/persistence) · [Official interrupts guide](https://docs.langchain.com/oss/python/langgraph/interrupts)
