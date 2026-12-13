# Writing Agents

Agent configurations are YAML files validated with Pydantic (`AgentConfig`).

## Fields

- `name` (str): agent name used for tracing and memory scoping.
- `description` (str): short description shown by `agentforge agents list`.
- `provider` (str or object): `openai_compat`, `anthropic`, or `ollama`, with optional `base_url`, `api_key_env`, `timeout_seconds`, and `max_retries`.
- `model` (str): model identifier passed to the provider.
- `system_prompt` (str): instructions for the agent.
- `tools` (list[str]): subset of built-in tools to expose.
- `mode`: `direct` or `planned`.
- `limits`: `max_steps`, `max_total_tokens`, `timeout_seconds`, `tool_timeout_seconds`, `max_tool_output_chars`.
- `memory`: `short_term_budget`, `keep_last_turns`, `long_term`, `auto_recall`, `recall_limit`, `db_path`.
- `workspace` (str): root directory for filesystem and shell tools.
- `allow_write` (bool): enables `write_file`, `move_file`, and `make_dir`.
- `allowed_commands` (list[str]): allowed command prefixes for `run_command`.
- `allow_private_http` (bool): disables private/loopback IP blocking in `http_get`.
- `max_replans` (int) and `max_parallel_steps` (int): planner-executor settings.

## Secrets Rule

Never place raw API keys in YAML. Use `api_key_env` to reference an environment variable. `load_agent_config` and `load_workflow_config` reject values matching common key patterns or named `api_key`, `secret`, or `password`.
