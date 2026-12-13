"""Safe arithmetic expression evaluator built on Python's ast module."""

import ast
import math
import operator
from collections.abc import Callable
from typing import Any

from agentforge.errors import ToolError
from agentforge.tools.decorator import Tool, tool

_BIN_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "degrees": math.degrees,
    "radians": math.radians,
    "floor": math.floor,
    "ceil": math.ceil,
}

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

_MAX_EXPONENT = 1000


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        if isinstance(node.value, bool):
            raise ToolError("Boolean values are not allowed in calc expressions.")
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise ToolError(f"Unknown constant '{node.id}' in expression.")
    if isinstance(node, ast.UnaryOp):
        unary_fn = _UNARY_OPS.get(type(node.op))
        if unary_fn is None:
            raise ToolError(f"Unsupported unary operator: {type(node.op).__name__}")
        result = unary_fn(_eval_node(node.operand))
        return float(result) if isinstance(result, float) else int(result)
    if isinstance(node, ast.BinOp):
        bin_fn = _BIN_OPS.get(type(node.op))
        if bin_fn is None:
            raise ToolError(f"Unsupported operator: {type(node.op).__name__}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
            raise ToolError(f"Exponent {right} exceeds limit of {_MAX_EXPONENT}.")
        result = bin_fn(left, right)
        return float(result) if isinstance(result, float) else int(result)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise ToolError("Only whitelisted math functions are allowed in calc.")
        if node.keywords:
            raise ToolError("Keyword arguments are not supported in calc.")
        args = [_eval_node(arg) for arg in node.args]
        result = _FUNCTIONS[node.func.id](*args)
        return float(result) if isinstance(result, float) else int(result)
    raise ToolError(f"Unsupported syntax in calc expression: {type(node).__name__}")


def safe_eval(expression: str) -> float | int:
    """Evaluate an arithmetic expression without using eval()."""
    if not expression.strip():
        raise ToolError("Expression must not be empty.")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ToolError(f"Invalid arithmetic expression '{expression}': {exc.msg}") from exc
    return _eval_node(tree)


def make_calc_tools() -> list[Tool]:
    """Create the safe AST-based calc tool."""

    @tool
    def calc(expression: str) -> str:
        """Evaluate a mathematical expression safely.

        Args:
            expression: Arithmetic expression using +, -, *, /, //, %, ** and math functions.
        """
        value = safe_eval(expression)
        return str(value)

    return [calc]
