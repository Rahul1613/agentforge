"""Tests for EventBus, JsonlTracer, and secret redaction."""

import asyncio
from pathlib import Path

from agentforge.events import Event, EventBus, JsonlTracer, redact_secrets


def test_redact_secrets_recursive() -> None:
    fake_bearer = "Bearer " + "tok_" + ("x" * 16)
    fake_sk = "sk-" + ("z" * 24)
    raw = {
        "Authorization": fake_bearer,
        "api_key": "value",
        "nested": {"note": f"leaked {fake_sk}", "items": [fake_bearer]},
    }
    cleaned = redact_secrets(raw)
    assert cleaned["Authorization"] == "[REDACTED]"
    assert cleaned["api_key"] == "[REDACTED]"
    assert fake_sk not in cleaned["nested"]["note"]
    assert "[REDACTED]" in cleaned["nested"]["note"]
    assert cleaned["nested"]["items"][0] == "Bearer [REDACTED]"


def test_event_bus_and_jsonl_tracer(tmp_path: Path) -> None:
    bus = EventBus()
    tracer = JsonlTracer(traces_dir=tmp_path)
    bus.subscribe(tracer)
    seen: list[Event] = []

    async def capture(event: Event) -> None:
        seen.append(event)

    bus.subscribe(capture)
    ev = Event(
        run_id="run-123",
        event_type="tool_call",
        agent="research",
        payload={"api_key": "should-hide", "tool": "calc"},
    )
    asyncio.run(bus.emit(ev))

    assert len(seen) == 1
    assert tracer.list_traces() == ["run-123"]
    loaded = tracer.load_trace("run-123")
    assert len(loaded) == 1
    assert loaded[0].payload["api_key"] == "[REDACTED]"
    assert loaded[0].payload["tool"] == "calc"

    bus.unsubscribe(capture)
    asyncio.run(bus.emit(ev))
    assert len(seen) == 1

    assert tracer.delete_trace("run-123") is True
    assert tracer.delete_trace("run-123") is False
    assert tracer.list_traces() == []
