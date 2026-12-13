# Tools

## Custom Tools

Use `@tool` on any typed sync or async Python function. Supported types include `str`, `int`, `float`, `bool`, `list[T]`, `dict`, `Optional`, `Literal`, `Enum`, and Pydantic models. Parameter descriptions are parsed from a Google-style `Args:` section.

Exceptions raised inside a tool are converted into `ToolResult(is_error=True)` so the agent loop continues. Outputs longer than `max_tool_output_chars` are truncated with `[truncated N characters]`.

## Built-in Tools

- **Filesystem (`filesystem.py`)**: `read_file`, `list_dir`, `file_info`, plus `write_file`, `move_file`, and `make_dir` when `allow_write: true`. Every path resolves inside the workspace root; traversal and symlink escapes raise `SandboxError`.
- **HTTP (`http.py`)**: `http_get` with timeout, byte cap, text content-type check, and private/loopback IP blocking unless `allow_private_http: true`.
- **Calc (`calc.py`)**: `calc` built on `ast` with `+ - * / // % **` and whitelisted math functions (`sqrt`, `log`, `log10`, `exp`, `sin`, `cos`, `tan`, `degrees`, `radians`, `floor`, `ceil`, `abs`, `round`, `min`, `max`). No `eval`.
- **Wikipedia (`wiki.py`)**: `wikipedia_search` and `wikipedia_summary` using the public MediaWiki APIs with a `User-Agent` header.
- **Shell (`shell.py`)**: `run_command` executing an argument list with `shell=False` inside the workspace root, restricted to configured prefix allowlists.
- **Memory (`memory.py`)**: `remember` and `recall` bound to `MemoryStore` for the active agent.
