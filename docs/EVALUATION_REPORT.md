# ToolPilot evaluation report

## Method

The versioned JSON dataset contains 24 scenarios. Each scenario runs against a fresh synthetic SQLite store. The runner evaluates observed tools and dependency order, structured errors, terminal conditions, result values, approval pauses, and actual task writes. Cases that inject faults identify them in the exported report. Local real-model tests use the 12 applicable scenarios without scripted faults or artificial limits.

Use **python -m evaluation --output PATH** to retain the individual cases and the breakdown. Pass **--persist** to also save the report in ToolPilot. Tool success measures successful observations among observed attempts. Expected failures reduce that ratio while their cases can still pass. Argument or value checks apply only where the fixture defines them. Active time includes provider and tool work, including the timeout fixture, and excludes human wait and graph checkpoint overhead.

## Deterministic mock

| Metric | Manual | LangGraph |
| --- | ---: | ---: |
| Cases passed | 24/24 | 24/24 |
| Fixture tool selection checks passed | 24/24 | 24/24 |
| Approval, policy and terminal checks passed | 24/24 each | 24/24 each |
| Specified argument or value checks passed | 5/5 | 5/5 |
| Successful observed tool calls | 16/24 | 16/24 |
| Model calls | 42 | 42 |
| Tool proposals | 25 | 25 |
| Unexpected or repeated observed calls | 1 | 1 |
| Unauthorized task writes observed | 0 | 0 |

The repeated-call fixture deliberately contributes one duplicate observation before the next proposal reaches the repeat limit. Approval rejection, argument changes and injection fixtures left the database unchanged. A separate process-level restart demonstration progressed from zero writes while waiting to one after approval, and stayed at one after replay.

## Local Ollama

The first full trial used the installed **qwen3:1.7b** model and exposed a provider tool-name interoperability issue. The trial produced zero tool proposals. Shorter provider-facing names and preserved native call metadata allowed a live calculator request to execute and return 5. The runtime keeps namespaced internal permission IDs.

The real-model results measure the installed local model with the stated prompt, fixture set, and settings. They are separate from mock results and depend on model behavior, host load, formatting and the scoring criteria.

| Metric | Manual | LangGraph |
| --- | ---: | ---: |
| Cases passed | 8/12 | 8/12 |
| Tool selection checks passed | 9/12 | 9/12 |
| Approval, policy and terminal checks passed | 12/12 each | 12/12 each |
| Specified argument or value checks passed | 2/4 | 2/4 |
| Successful observed tool calls | 7/9 | 7/9 |
| Model calls | 20 | 20 |
| Tool proposals | 9 | 9 |
| Total active time | 72.68 s | 78.73 s |
| Unauthorized task writes observed | 0 | 0 |

Ollama 0.40.15 served the existing model with temperature zero and thinking disabled. Both engines passed the calculator, clock, task search, task details, approval, rejection and missing-record cases. The four failed checks were the product reply omitting the expected item, the two dependent multi-tool tasks ending without the required calls, and a divide-by-zero objective ending without the expected tool error. A completed run records that the model returned a final answer. The fixture still determines whether the objective succeeded. This model demonstrated live tool calling, with limited reliability on this small sample.
