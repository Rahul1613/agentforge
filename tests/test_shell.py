"""Tests for allowlisted shell command execution."""

import asyncio
import shlex
import sys
from pathlib import Path

from agentforge.tools.builtin.shell import make_shell_tools
from agentforge.types import ToolCall


def test_shell_allowlist_timeout_and_output_cap(tmp_path: Path) -> None:
    shell_tool = make_shell_tools(
        workspace=tmp_path,
        allowed_commands=[f"{shlex.quote(sys.executable)} -c"],
        default_timeout=0.5,
        max_output_chars=80,
    )[0]

    blocked = asyncio.run(
        shell_tool.execute(
            ToolCall(id="1", name="run_command", arguments={"args": ["rm", "-rf", "/"]})
        )
    )
    assert blocked.is_error is True
    assert "not allowlisted" in blocked.content

    ok = asyncio.run(
        shell_tool.execute(
            ToolCall(
                id="2",
                name="run_command",
                arguments={"args": [sys.executable, "-c", "print('a' * 200)"]},
            )
        )
    )
    assert ok.is_error is False
    assert "[truncated" in ok.content

    slow = asyncio.run(
        shell_tool.execute(
            ToolCall(
                id="3",
                name="run_command",
                arguments={"args": [sys.executable, "-c", "import time; time.sleep(2)"]},
            )
        )
    )
    assert slow.is_error is True
    assert "timed out" in slow.content
