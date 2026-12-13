# Organizer Example

Inspects a directory and proposes a file organization plan. Runs in dry-run mode by default
(`allow_write: false`, `apply_changes: false`).

## Prerequisites

Set `OPENAI_API_KEY` (or override with `--provider ollama --model <local-model>`).

## Run

Dry-run (default, changes nothing):

```bash
export OPENAI_API_KEY=...
agentforge run organizer --workspace ./messy_dir "Group files by extension into subfolders"
```

Apply changes (enables `move_file` and `make_dir`):

```bash
agentforge run organizer --workspace ./messy_dir --apply "Group files by extension into subfolders"
```

## What to Expect

In dry-run mode, `move_file` and `make_dir` are not registered, so the agent outputs a move plan
without modifying disk. Passing `--apply` enables write tools inside the workspace only.
