"""Provider-neutral core message, tool, usage, and run result types."""

from typing import Any, Literal

from pydantic import BaseModel, Field

Role = Literal["system", "user", "assistant", "tool"]

StopReason = Literal[
    "completed",
    "tool_calls",
    "max_steps",
    "max_tokens",
    "timeout",
    "loop_detected",
    "max_handoffs",
    "ping_pong",
    "error",
]


class ToolCall(BaseModel):
    """A tool invocation requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    raw_arguments: str | None = None
    parse_error: str | None = None


class ToolResult(BaseModel):
    """The result returned to the model after running a tool."""

    call_id: str
    name: str
    content: str
    is_error: bool = False


class Message(BaseModel):
    """A single conversation message exchanged with a provider."""

    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class Usage(BaseModel):
    """Token usage reported for one or more model calls."""

    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class LLMResponse(BaseModel):
    """Normalized response returned by every provider implementation."""

    message: Message
    usage: Usage = Field(default_factory=Usage)
    stop_reason: str = "stop"
    raw_model: str = ""


class ToolSpec(BaseModel):
    """Provider-neutral schema describing a callable tool."""

    name: str
    description: str
    parameters: dict[str, Any]


class RunResult(BaseModel):
    """Outcome of an agent, planner, or workflow run."""

    output: str
    steps: int
    usage: Usage
    trace_id: str
    stop_reason: StopReason
