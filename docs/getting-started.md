# Getting Started

## Prerequisites

- Python 3.11 or 3.12
- Either an API key for an OpenAI-compatible or Anthropic endpoint, or a running Ollama server

## Install

```bash
git clone https://github.com/Rahul1613/agentforge.git
cd agentforge
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Verify the CLI and environment:

```bash
agentforge --help
agentforge doctor
```

## Check a YAML file offline

Run `agentforge config validate examples/research/agent.yaml` for an agent or
`agentforge config validate examples/workflow/workflow.yaml --workflow` for a workflow.
Validation uses the same YAML and raw secret checks as a run. It exits with code 0
on success or 2 with a configuration error. No provider credentials are needed.

## Run Your First Agent

With OpenAI:

```bash
export OPENAI_API_KEY=...
agentforge run research "Compare the orbital periods of Mars and Ceres"
```

With a local Ollama model:

```bash
agentforge run research --provider ollama --model qwen2.5:7b "Summarize SQLite FTS5"
```

Inspect the trace produced by the run:

```bash
agentforge trace list
agentforge trace show <trace_id>
agentforge trace export <trace_id>
agentforge trace export <trace_id> --output trace.md
```

Export writes a Markdown table to standard output or the chosen file. Check
the details for private text before pasting a trace into a public issue.

## Run a Multi-Agent Workflow

```bash
agentforge workflow run examples/workflow/workflow.yaml "Write a factual note on SQLite FTS5"
```

## Manage Long-Term Memory

```bash
agentforge memory add "Prefer pytest -q for unit tests" --agent coder --tags testing
agentforge memory search "pytest" --agent coder
agentforge memory list --agent coder
```
