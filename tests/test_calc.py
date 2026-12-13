"""Tests for the AST-based calc tool."""

import asyncio
import math

import pytest

from agentforge.errors import ToolError
from agentforge.tools.builtin.calc import make_calc_tools, safe_eval
from agentforge.types import ToolCall


def test_safe_eval_math_and_rejection() -> None:
    assert safe_eval("2 + 3 * 4") == 14
    assert safe_eval("10 // 3") == 3
    assert safe_eval("10 % 3") == 1
    assert safe_eval("2 ** 5") == 32
    assert safe_eval("sqrt(16)") == 4.0
    assert safe_eval("degrees(pi)") == 180.0
    assert safe_eval("radians(180)") == math.pi
    assert safe_eval("-5") == -5

    with pytest.raises(ToolError):
        safe_eval("__import__('os').system('ls')")
    with pytest.raises(ToolError):
        safe_eval("2 ** 5000")
    with pytest.raises(ToolError):
        safe_eval("")

    calc_tool = make_calc_tools()[0]
    res = asyncio.run(
        calc_tool.execute(ToolCall(id="1", name="calc", arguments={"expression": "6*7"}))
    )
    assert res.content == "42"
