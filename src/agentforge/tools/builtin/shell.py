"""Allowlisted shell command execution tool without shell=True."""

import shlex
import subprocess
from collections.abc import Sequence
from pathlib import Path

from agentforge.errors import SandboxError, ToolError
from agentforge.tools.decorator import Tool, tool


def _parse_allowlist(allowed_commands: Sequence[str]) -> list[tuple[str, ...]]:
    prefixes: list[tuple[str, ...]] = []
    for entry in allowed_commands:
        tokens = tuple(shlex.split(entry))
        if tokens:
            prefixes.append(tokens)
    return prefixes


def _is_allowed(args: list[str], prefixes: list[tuple[str, ...]]) -> bool:
    if not args:
        return False
    for prefix in prefixes:
        if len(args) >= len(prefix) and tuple(args[: len(prefix)]) == prefix:
            return True
    return False


def make_shell_tools(
    *,
    workspace: Path,
    allowed_commands: Sequence[str],
    default_timeout: float = 30.0,
    max_output_chars: int = 8_000,
) -> list[Tool]:
    """Create the allowlisted run_command tool bound to a workspace directory."""
    cwd_root = workspace.resolve()
    prefixes = _parse_allowlist(allowed_commands)

    @tool
    def run_command(args: list[str], timeout_seconds: float | None = None) -> str:
        """Run an allowlisted command inside the workspace without a shell.

        Args:
            args: Command and arguments as a list, e.g. ["python", "-m", "pytest"].
            timeout_seconds: Optional timeout override in seconds.
        """
        if not prefixes:
            raise SandboxError("No commands are allowlisted in agent config.")
        if not _is_allowed(args, prefixes):
            joined = " ".join(args)
            allowed_str = ", ".join(" ".join(p) for p in prefixes)
            raise SandboxError(
                f"Command '{joined}' is not allowlisted. Allowed prefixes: {allowed_str}."
            )
        timeout = min(timeout_seconds or default_timeout, default_timeout)
        try:
            proc = subprocess.run(
                args,
                cwd=cwd_root,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ToolError(f"Command '{args[0]}' timed out after {timeout}s.") from exc
        except FileNotFoundError as exc:
            raise ToolError(f"Executable not found: '{args[0]}'.") from exc

        parts = [f"exit_code={proc.returncode}"]
        if proc.stdout:
            parts.append(f"stdout:\n{proc.stdout}")
        if proc.stderr:
            parts.append(f"stderr:\n{proc.stderr}")
        output = "\n".join(parts)
        if len(output) > max_output_chars:
            overflow = len(output) - max_output_chars
            return f"{output[:max_output_chars]}\n[truncated {overflow} characters]"
        return output

    return [run_command]
