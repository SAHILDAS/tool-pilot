# Human approval

Reads can proceed under the run policy. Task creation changes state and needs explicit approval. The operator sees validated arguments, the affected resource, the effect, and the deadline.

A digest binds the approval to the run, tool call, tool version, and canonical arguments. The decision is durable and rejects conflicts. The executor rechecks permission before the write. The task and its receipt commit together. Replayed execution returns the existing receipt.

Experiment 7 demonstrates approval and rejection. The process restart demo shows how the same run resumes from durable state. The tests also simulate a committed write followed by interruption before checkpoint advancement, and verify one task remains.

Common mistakes include letting the model approve a call, reusing a single action grant across proposals, and letting arguments change after review.

Interview prompt. How would you let a human edit a proposed action while preserving an auditable approval?
