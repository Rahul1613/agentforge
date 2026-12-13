# Multi-Agent Workflows

A workflow YAML defines:

- `name`: workflow identifier
- `entry`: name of the starting agent
- `max_handoffs`: maximum total handoffs allowed before stopping
- `agents`: mapping of agent name to `WorkflowAgentConfig` (standard agent fields plus `peers`)

## Runtime Tools

During `Workflow.run`, each agent automatically receives:

- `read_scratchpad(key="")`: read one or all entries from the shared workflow dict
- `write_scratchpad(key, value)`: write an entry to the shared workflow dict
- `handoff(agent, reason, context)`: queue a transfer to an allowed peer listed in `peers`

## Termination Rules

- If an agent finishes without calling `handoff`, its output becomes the workflow result.
- If `handoff_count` exceeds `max_handoffs`, the workflow stops with `stop_reason="max_handoffs"`.
- If the last four handoffs alternate between two agents (`A -> B -> A -> B`) with zero scratchpad activity, the workflow stops with `stop_reason="ping_pong"`.
