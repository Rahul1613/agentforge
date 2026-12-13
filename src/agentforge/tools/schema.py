"""JSON Schema generation from Python type hints and Google-style docstrings."""

import inspect
import re
from collections.abc import Callable
from typing import Any, get_type_hints

from pydantic import BaseModel, Field, create_model

from agentforge.errors import ToolError

_ARG_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(?:\s*\([^)]*\))?:\s*(.*)$")


def parse_google_docstring(doc: str | None) -> tuple[str, dict[str, str]]:
    """Extract summary text and per-argument descriptions from a Google docstring."""
    if not doc:
        return "", {}
    lines = inspect.cleandoc(doc).splitlines()
    summary_lines: list[str] = []
    summary_done = False
    arg_docs: dict[str, str] = {}
    in_args = False
    current_arg: str | None = None

    for line in lines:
        stripped = line.strip()
        if stripped in {"Args:", "Arguments:"}:
            in_args = True
            summary_done = True
            current_arg = None
            continue
        if in_args and stripped in {
            "Returns:",
            "Raises:",
            "Yields:",
            "Examples:",
            "Note:",
            "Notes:",
        }:
            in_args = False
            current_arg = None
            continue
        if not in_args:
            if not summary_done:
                if stripped:
                    summary_lines.append(stripped)
                elif summary_lines:
                    summary_done = True
            continue

        if not stripped:
            continue
        match = _ARG_LINE.match(stripped)
        if match and not line.startswith((" " * 8, "\t\t")):
            current_arg = match.group(1)
            arg_docs[current_arg] = match.group(2).strip()
        elif current_arg:
            arg_docs[current_arg] = f"{arg_docs[current_arg]} {stripped}".strip()

    return " ".join(summary_lines), arg_docs


def _strip_titles(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {k: _strip_titles(v) for k, v in schema.items() if k != "title"}
    if isinstance(schema, list):
        return [_strip_titles(item) for item in schema]
    return schema


def build_parameters_schema(fn: Callable[..., Any]) -> tuple[dict[str, Any], type[BaseModel]]:
    """Build a JSON Schema and Pydantic validation model from a function signature."""
    sig = inspect.signature(fn)
    try:
        hints = get_type_hints(fn)
    except Exception as exc:
        raise ToolError(f"Failed to resolve type hints for tool '{fn.__name__}': {exc}") from exc

    _, arg_docs = parse_google_docstring(inspect.getdoc(fn))
    fields: dict[str, Any] = {}
    for param_name, param in sig.parameters.items():
        if param.kind in {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}:
            raise ToolError(
                f"Tool '{fn.__name__}' uses *{param_name}, "
                "which cannot be represented as JSON Schema."
            )
        annotation = hints.get(param_name, Any)
        default: Any = ... if param.default is inspect.Parameter.empty else param.default
        description = arg_docs.get(param_name)
        if description:
            fields[param_name] = (annotation, Field(default=default, description=description))
        else:
            fields[param_name] = (annotation, default)

    model = create_model(f"{fn.__name__}_Args", **fields)
    raw_schema = model.model_json_schema()
    schema = _strip_titles(raw_schema)
    schema.setdefault("type", "object")
    schema.setdefault("properties", {})
    return schema, model
