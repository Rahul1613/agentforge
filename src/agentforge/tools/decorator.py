"""@tool decorator and validated async Tool execution wrapper."""

import asyncio
import inspect
import json
from collections.abc import Callable
from typing import Any, overload

from pydantic import BaseModel, ValidationError

from agentforge.tools.schema import build_parameters_schema, parse_google_docstring
from agentforge.types import ToolCall, ToolResult, ToolSpec


def _format_output(value: Any, max_chars: int) -> str:
    if isinstance(value, str):
        text = value
    elif isinstance(value, BaseModel):
        text = value.model_dump_json()
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except TypeError:
            text = str(value)

    if len(text) <= max_chars:
        return text
    overflow = len(text) - max_chars
    return f"{text[:max_chars]}\n[truncated {overflow} characters]"


class Tool:
    """Callable tool with Pydantic argument validation, timeout, and output capping."""

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> None:
        self._fn = fn
        self._is_async = inspect.iscoroutinefunction(fn)
        self.name = name or fn.__name__
        doc_summary, _ = parse_google_docstring(inspect.getdoc(fn))
        self.description = description if description is not None else doc_summary
        self.parameters, self._args_model = build_parameters_schema(fn)

    def to_spec(self) -> ToolSpec:
        """Export the provider-neutral ToolSpec."""
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )

    async def execute(
        self,
        call: ToolCall,
        *,
        timeout_seconds: float = 30.0,
        max_output_chars: int = 8_000,
    ) -> ToolResult:
        """Validate arguments and execute the tool without crashing the agent loop."""
        if call.parse_error:
            return ToolResult(
                call_id=call.id,
                name=self.name,
                content=call.parse_error,
                is_error=True,
            )

        try:
            validated = self._args_model.model_validate(call.arguments)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
            )
            return ToolResult(
                call_id=call.id,
                name=self.name,
                content=f"Invalid arguments for tool '{self.name}': {details}",
                is_error=True,
            )

        kwargs = {field: getattr(validated, field) for field in self._args_model.model_fields}

        try:
            if self._is_async:
                result = await asyncio.wait_for(self._fn(**kwargs), timeout=timeout_seconds)
            else:
                result = await asyncio.wait_for(
                    asyncio.to_thread(self._fn, **kwargs),
                    timeout=timeout_seconds,
                )
        except TimeoutError:
            return ToolResult(
                call_id=call.id,
                name=self.name,
                content=f"Tool '{self.name}' timed out after {timeout_seconds}s.",
                is_error=True,
            )
        except Exception as exc:
            return ToolResult(
                call_id=call.id,
                name=self.name,
                content=f"{type(exc).__name__}: {exc}",
                is_error=True,
            )

        return ToolResult(
            call_id=call.id,
            name=self.name,
            content=_format_output(result, max_output_chars),
            is_error=False,
        )


@overload
def tool(fn: Callable[..., Any]) -> Tool: ...


@overload
def tool(
    fn: None = None,
    *,
    name: str | None = None,
    description: str | None = None,
) -> Callable[[Callable[..., Any]], Tool]: ...


def tool(
    fn: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
) -> Tool | Callable[[Callable[..., Any]], Tool]:
    """Turn a typed Python function into an AgentForge Tool."""

    def wrapper(func: Callable[..., Any]) -> Tool:
        return Tool(func, name=name, description=description)

    if fn is not None:
        return wrapper(fn)
    return wrapper
