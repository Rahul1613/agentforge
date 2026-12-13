# Multi-Agent Workflow Example

Runs a three-agent pipeline: `researcher` -> `writer` -> `reviewer`.

## Prerequisites

Set `OPENAI_API_KEY`.

## Run

```bash
export OPENAI_API_KEY=...
agentforge workflow run examples/workflow/workflow.yaml "Write a brief factual note on SQLite FTS5"
```

## What to Expect

The `researcher` collects facts and stores them in the shared scratchpad, hands off to `writer`
to draft the note, and `writer` hands off to `reviewer` to produce the final answer.
Use `agentforge trace show <trace_id>` to inspect each `handoff` event.
