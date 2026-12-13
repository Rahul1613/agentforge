# Coder Example

Writes Python files and runs allowlisted `python -m pytest` and `python` commands inside a
sandboxed workspace directory.

## Prerequisites

Set `OPENAI_API_KEY` (or override with `--provider ollama --model <local-model>`).

## Run

```bash
export OPENAI_API_KEY=...
mkdir -p ./sandbox
agentforge run coder --workspace ./sandbox "Build a small slugify module with pytest tests and run them"
```

## What to Expect

The agent writes module and test files only inside `./sandbox`, executes `python -m pytest`,
fixes any failures it sees, and finishes with a summary of the created files and test outcome.
Paths escaping `./sandbox` and commands outside the allowlist are blocked.
