"""Tests for Agent tool-use loop, limits, auto-recall, and loop detection."""

import asyncio
from pathlib import Path

import pytest

from agentforge.agent import Agent, build_agent_from_config
from agentforge.config import AgentConfig, LimitsConfig, MemoryConfig
from agentforge.events import Event, EventBus
from agentforge.memory.long_term import MemoryStore
from agentforge.tools import ToolRegistry, tool
from agentforge.types import LLMResponse, Message, ToolCall, Usage
from tests.fakes import ScriptedProvider, text_response


@pytest.mark.parametrize(
    ("allow_write", "expected"),
    [(False, ["read_file"]), (True, ["read_file", "write_file"])],
)
def test_build_agent_filters_workspace_tools(
    tmp_path: Path, allow_write: bool, expected: list[str]
) -> None:
    provider = ScriptedProvider([text_response("ready")])
    config = AgentConfig(
        name="reader",
        model="scripted",
        system_prompt="Read files.",
        workspace=str(tmp_path),
        tools=["read_file", "write_file"],
        allow_write=allow_write,
    )

    agent = build_agent_from_config(config, provider=provider)

    assert isinstance(agent, Agent)
    assert agent.provider is provider
    assert [item.name for item in agent.tools.list()] == expected
    assert agent.memory_store is None
    assert asyncio.run(agent.run("Ready?")).output == "ready"


def test_build_agent_opens_configured_memory(tmp_path: Path) -> None:
    db_path = tmp_path / "notes.db"
    config = AgentConfig(
        name="helper",
        model="scripted",
        system_prompt="Remember notes.",
        memory=MemoryConfig(long_term=True, db_path=str(db_path)),
    )

    agent = build_agent_from_config(config, provider=ScriptedProvider([]))

    assert isinstance(agent.memory_store, MemoryStore)
    try:
        assert agent.memory_store.db_path == db_path
        assert db_path.is_file()
        assert agent.tools.list() == []
    finally:
        agent.memory_store.close()


def test_agent_tool_loop_and_auto_recall() -> None:
    store = MemoryStore(":memory:")
    store.add("Preferred language is Python 3.12", agent="helper", tags=["prefs"])

    @tool
    def add(a: int, b: int) -> int:
        return a + b

    provider = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[
                        ToolCall(id="1", name="add", arguments={"a": 2, "b": 3}),
                        ToolCall(id="2", name="add", arguments={"a": 4, "b": 5}),
                    ],
                ),
                usage=Usage(input_tokens=10, output_tokens=5),
            ),
            text_response("Results are 5 and 9."),
        ]
    )
    bus = EventBus()
    events: list[str] = []

    async def record(event: Event) -> None:
        events.append(event.event_type)

    bus.subscribe(record)
    agent = Agent(
        name="helper",
        provider=provider,
        model="scripted",
        system_prompt="Use tools.",
        tools=ToolRegistry([add]),
        memory_store=store,
        auto_recall=True,
        event_bus=bus,
    )
    result = asyncio.run(agent.run("Python addition"))
    assert result.stop_reason == "completed"
    assert result.output == "Results are 5 and 9."
    assert result.steps == 2
    assert any("Recalled notes" in m.content for m in provider.calls[0])
    assert "run_started" in events and "run_finished" in events
    assert events.count("tool_call") == 2
    store.close()


def test_agent_max_steps_and_loop_detection() -> None:
    @tool
    def ping() -> str:
        return "pong"

    # max_steps hit
    p_steps = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[ToolCall(id=f"c{i}", name="ping", arguments={"x": i})],
                )
            )
            for i in range(3)
        ]
    )
    agent_steps = Agent(
        name="limiter",
        provider=p_steps,
        model="scripted",
        system_prompt="sys",
        tools=ToolRegistry([ping]),
        limits=LimitsConfig(max_steps=2),
    )
    res_steps = asyncio.run(agent_steps.run("go"))
    assert res_steps.stop_reason == "max_steps"

    # loop detection: identical tool call 4 times (3rd injects correction, 4th aborts)
    p_loop = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[ToolCall(id=f"c{i}", name="ping", arguments={})],
                )
            )
            for i in range(5)
        ]
    )
    agent_loop = Agent(
        name="looper",
        provider=p_loop,
        model="scripted",
        system_prompt="sys",
        tools=ToolRegistry([ping]),
        limits=LimitsConfig(max_steps=6),
    )
    res_loop = asyncio.run(agent_loop.run("repeat"))
    assert res_loop.stop_reason == "loop_detected"


def test_agent_max_tokens_limit() -> None:
    @tool
    def ping() -> str:
        return "pong"

    provider = ScriptedProvider(
        [
            LLMResponse(
                message=Message(
                    role="assistant",
                    content="",
                    tool_calls=[ToolCall(id="1", name="ping", arguments={})],
                ),
                usage=Usage(input_tokens=60, output_tokens=60),
            ),
        ]
    )
    agent = Agent(
        name="tok",
        provider=provider,
        model="scripted",
        system_prompt="sys",
        tools=ToolRegistry([ping]),
        limits=LimitsConfig(max_total_tokens=100, max_steps=5),
    )
    result = asyncio.run(agent.run("go"))
    assert result.stop_reason == "max_tokens"
