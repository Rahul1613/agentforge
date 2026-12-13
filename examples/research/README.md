# Research Example

Runs a planned research workflow using `wikipedia_search`, `wikipedia_summary`, `http_get`, and `calc`.

## Prerequisites

Set `OPENAI_API_KEY` (or override with `--provider ollama --model <local-model>`).

## Run

```bash
export OPENAI_API_KEY=...
agentforge run research "Compare the orbital period and semi-major axis of Mars and Ceres"
```

## What to Expect

The planner creates a multi-step DAG, fetches Wikipedia summaries and any referenced pages,
checks ratios with `calc`, and synthesizes a markdown brief citing the URLs it actually fetched.
A JSONL trace of every step and tool call is saved under `~/.agentforge/traces/`.
