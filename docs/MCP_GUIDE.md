# Model Context Protocol

MCP standardizes how a host negotiates capabilities with a server through a client. Servers can expose tools for invocation, resources as data, and reusable prompts. ToolPilot is the host. Its client initializes a session, lists capabilities, validates the catalog, and invokes permitted tools.

A function call is a model proposal. REST supplies an application-specific HTTP interface. MCP supplies client/server interactions and discovery. LangGraph orchestrates execution. ToolPilot owns authorization and approval.

The MVP uses stdio so the client owns the subprocess and exchanges protocol messages over pipes. Streamable HTTP is a network transport. The adapter uses the locked official Python SDK 1.30.0 and registers two read-only capabilities. A fixed launch command, narrow environment, schema validation, namespaces, bounded outputs and cleanup control the integration boundary.

Try experiment 9 and compare an MCP product lookup with the corresponding local built-in. Both use the same runtime checks. Interview prompt. Why does a tool description in a discovered catalog deserve the same trust treatment as a retrieved document?

[Official Python MCP SDK 1.30.0](https://github.com/modelcontextprotocol/python-sdk/tree/v1.30.0)
