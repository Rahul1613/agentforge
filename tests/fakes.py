"""Deterministic test doubles for AgentForge tests."""

from collections.abc import Sequence

from agentforge.types import LLMResponse, Message, ToolSpec, Usage


class ScriptedProvider:
    """Returns queued LLMResponse objects and records received calls."""

    name = "scripted"

    def __init__(self, responses: Sequence[LLMResponse | Exception]) -> None:
        self._queue: list[LLMResponse | Exception] = list(responses)
        self.calls: list[list[Message]] = []

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str,
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.0,
    ) -> LLMResponse:
        self.calls.append(list(messages))
        if not self._queue:
            raise AssertionError("ScriptedProvider ran out of queued responses.")
        item = self._queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def text_response(
    text: str,
    *,
    input_tokens: int = 10,
    output_tokens: int = 5,
    stop_reason: str = "stop",
) -> LLMResponse:
    return LLMResponse(
        message=Message(role="assistant", content=text),
        usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens),
        stop_reason=stop_reason,
        raw_model="scripted-model",
    )
