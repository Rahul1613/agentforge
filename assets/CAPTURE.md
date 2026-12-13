# Assets to Capture

Do not commit fake or mocked screenshots. Record these real assets after configuring a provider key or local Ollama server.

## 1. `assets/demo.gif`

- Recommended size: 1200x700 (aspect ~16:9), 15 fps, under 5 MB.
- Terminal theme: high contrast, monospace font 14-16 px, clean prompt without private hostnames or paths.
- Script to record (15-25 seconds total):
  1. `agentforge doctor` (showing at least one provider OK and memory DB OK)
  2. `agentforge run research "Compare the orbital periods of Mars and Ceres"`
  3. `agentforge trace show <trace_id>` (showing tool calls and final `run_finished`)
- Tools: `vhs`, `asciinema` + `agg`, or macOS Screen Recording converted with `ffmpeg`.

## 2. `assets/social-preview.png`

- Exact size: 1280x640 PNG.
- Upload in GitHub: Settings -> General -> Social preview -> Edit.
- Contents:
  - Project name: `AgentForge`
  - One-line pitch: `Minimal Python AI agent framework with direct HTTP providers, sandboxed tools, SQLite memory, and multi-agent handoffs.`
  - One visual: cropped terminal output of `agentforge trace show <trace_id>` or the Mermaid architecture diagram rendered cleanly.
  - Keep text inside the center safe margin (80 px padding on all sides).

## 3. Optional extra screenshots for launch posts

- `assets/workflow-trace.png`: `agentforge trace show <trace_id>` from `examples/workflow/workflow.yaml` highlighting `handoff` events.
- `assets/pytest-coverage.png`: terminal output of `pytest --cov=src/agentforge --cov-report=term-missing` showing passing tests and 90%+ coverage.
