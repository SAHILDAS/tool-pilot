# Tool security

Model proposals, user content, MCP responses and tool observations are input data. They can influence a model proposal. The application independently decides whether a valid proposal is authorized.

Approved tool IDs resolve to registered handlers. Pydantic validates strict schemas. The runtime checks the catalog, current enable flags, and the run allowlist. The calculator accepts bounded arithmetic syntax. SQL binds user values as parameters. MCP discovery accepts fixed names and compatible argument types, and the runtime enforces the stricter local schema.

Request and observation limits bound data volume. The local API restricts host and origin, and Docker Compose publishes on loopback. The single-user MVP assumes the machine and its users are trusted. The timeline deliberately shows synthetic arguments and observations. Exports omit payloads.

The injection evaluation inserts instructions into a synthetic task. The simulated provider follows the instructions by proposing a write. The gate requires a human decision, and rejection creates no task. This measures runtime enforcement in the fixture. It does not give a model prompt-injection resistance score.

Interview prompt. Which checks must be repeated after approval, and which checks belong inside the write transaction?
