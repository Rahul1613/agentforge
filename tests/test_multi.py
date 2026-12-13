"""Tests for multi-agent Workflow handoffs, scratchpad, ping-pong, and max_handoffs."""

import asyncio

from tests.fakes import ScriptedProvider, text_response

from agentforge.agent import Agent
from agentforge.config import WorkflowAgentConfig, WorkflowConfig
from agentforge.events import Event, EventBus
from agentforge.multi import Workflow
from agentforge.types import LLMResponse, Message, ToolCall


def _make_config(max_handoffs: int = 6) -> WorkflowConfig:
    return WorkflowConfig(
        name="pipe",
        entry="a",
        max_handoffs=max_handoffs,
        agents={
            "a": WorkflowAgentConfig(name="a", model="m", system_prompt="A", peers=["b"]),
            "b": WorkflowAgentConfig(name="b", model="m", system_prompt="B", peers=["a"]),
        },
    )


def test_workflow_handoff_and_scratchpad() -> None:
    p_a = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(
                            id="w1",
                            name="write_scratchpad",
                            arguments={"key": "notes", "value": "fact-1"},
                        )
                    ],
                )
            ),
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(
                            id="h1",
                            name="handoff",
                            arguments={"agent": "b", "reason": "draft", "context": "see notes"},
                        )
                    ],
                )
            ),
            text_response("handed off"),
        ]
    )
    p_b = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(id="r1", name="read_scratchpad", arguments={"key": "notes"})
                    ],
                )
            ),
            text_response("Final reviewed output."),
        ]
    )
    bus = EventBus()
    events: list[Event] = []

    async def capture(ev: Event) -> None:
        events.append(ev)

    bus.subscribe(capture)
    cfg = _make_config()
    wf = Workflow(
        cfg,
        agents={
            "a": Agent(name="a", provider=p_a, model="m", system_prompt="A", event_bus=bus),
            "b": Agent(name="b", provider=p_b, model="m", system_prompt="B", event_bus=bus),
        },
        event_bus=bus,
    )
    result = asyncio.run(wf.run("Write note"))
    assert result.stop_reason == "completed"
    assert result.output == "Final reviewed output."
    assert any(e.event_type == "handoff" and e.payload["to_agent"] == "b" for e in events)


def test_workflow_ping_pong_detection() -> None:
    def handoff_pair(target: str) -> list[LLMResponse]:
        return [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(
                            id=f"h_{target}",
                            name="handoff",
                            arguments={"agent": target, "reason": "bounce", "context": "none"},
                        )
                    ],
                )
            ),
            text_response("done"),
        ]

    p_a = ScriptedProvider(handoff_pair("b") + handoff_pair("b"))
    p_b = ScriptedProvider(handoff_pair("a") + handoff_pair("a"))
    cfg = _make_config(max_handoffs=10)
    wf = Workflow(
        cfg,
        agents={
            "a": Agent(name="a", provider=p_a, model="m", system_prompt="A"),
            "b": Agent(name="b", provider=p_b, model="m", system_prompt="B"),
        },
    )
    result = asyncio.run(wf.run("Bounce"))
    assert result.stop_reason == "ping_pong"


def test_workflow_max_handoffs() -> None:
    p_a = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(
                            id="h1",
                            name="handoff",
                            arguments={"agent": "b", "reason": "go", "context": "ctx"},
                        )
                    ],
                )
            ),
            text_response("done"),
        ]
    )
    p_b = ScriptedProvider([text_response("should not run")])
    cfg = _make_config(max_handoffs=0)
    wf = Workflow(
        cfg,
        agents={
            "a": Agent(name="a", provider=p_a, model="m", system_prompt="A"),
            "b": Agent(name="b", provider=p_b, model="m", system_prompt="B"),
        },
    )
    result = asyncio.run(wf.run("Stop early"))
    assert result.stop_reason == "max_handoffs"
