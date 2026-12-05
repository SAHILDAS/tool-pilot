# Function and tool calling

A tool definition is a contract the provider can read. It includes a name, description, and JSON Schema. The provider can return a proposal with arguments. ToolPilot assigns a stable call ID and resolves the provider name through the registry. After validation and authorization, the runtime invokes the handler and correlates the observation with the proposal.

The adapter translates provider formats. The controller decides when to call the model. The registry owns definitions and handlers. The policy engine makes an authorization decision. The executor handles invocation, errors and observations. The runtime persists state and enforces limits.

Run experiment 1 to see a proposal, then experiment 2 to see validation and execution. A numeric value for a string expression yields a structured argument error. A batch can contain independent calls. Sequential model turns let later calls use earlier results. Running independent reads concurrently can save time and complicate ordering, budgets and approvals.

Common errors include trusting the provider to validate arguments, resolving arbitrary callable names from text, and omitting a result for a proposed call. Interview prompt. How would you map canonical tool IDs to provider aliases without permitting collisions?
