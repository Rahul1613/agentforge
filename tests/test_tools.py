"""Tests for @tool execution, validation, timeout, truncation, and ToolRegistry."""

import asyncio
import time

import pytest

from agentforge.errors import ToolError
from agentforge.tools import ToolRegistry, tool
from agentforge.types import ToolCall


def test_tool_validation_error_and_truncation() -> None:
    @tool
    def repeat(text: str, count: int) -> str:
        """Repeat text count times.

        Args:
            text: Input string.
            count: Number of repetitions.
        """
        return text * count

    bad = asyncio.run(
        repeat.execute(ToolCall(id="1", name="repeat", arguments={"text": "a", "count": "bad"}))
    )
    assert bad.is_error is True
    assert "Invalid arguments" in bad.content

    big = asyncio.run(
        repeat.execute(
            ToolCall(id="2", name="repeat", arguments={"text": "x", "count": 200}),
            max_output_chars=50,
        )
    )
    assert big.is_error is False
    assert "[truncated 150 characters]" in big.content


def test_tool_parse_error_exception_and_timeout() -> None:
    @tool
    def slow() -> str:
        time.sleep(0.5)
        return "done"

    @tool
    def boom() -> str:
        raise ValueError("exploded")

    parse_err = asyncio.run(
        boom.execute(ToolCall(id="1", name="boom", arguments={}, parse_error="Bad JSON"))
    )
    assert parse_err.is_error is True
    assert "Bad JSON" in parse_err.content

    exc_res = asyncio.run(boom.execute(ToolCall(id="2", name="boom", arguments={})))
    assert exc_res.is_error is True
    assert "ValueError: exploded" in exc_res.content

    timeout_res = asyncio.run(
        slow.execute(ToolCall(id="3", name="slow", arguments={}), timeout_seconds=0.05)
    )
    assert timeout_res.is_error is True
    assert "timed out" in timeout_res.content


def test_tool_registry_operations() -> None:
    @tool
    def one() -> str:
        return "1"

    @tool
    def two() -> str:
        return "2"

    r1 = ToolRegistry([one])
    r2 = ToolRegistry([two])
    merged = r1.merge(r2)
    assert [t.name for t in merged.list()] == ["one", "two"]
    assert [t.name for t in merged.filter(["two"]).list()] == ["two"]
    assert len(merged.specs()) == 2
    with pytest.raises(ToolError, match="Unknown tool"):
        r1.get("missing")
