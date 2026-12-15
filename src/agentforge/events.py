"""In-process async event bus and JSONL tracer with secret redaction."""

import html
import json
import os
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

EventType = Literal[
    "run_started",
    "model_request",
    "model_response",
    "tool_call",
    "tool_result",
    "limit_hit",
    "handoff",
    "plan_created",
    "plan_step_started",
    "plan_step_finished",
    "run_finished",
]

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "api_key",
        "apikey",
        "x-api-key",
        "token",
        "secret",
        "password",
        "bearer",
    }
)

_TOKEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
)


class Event(BaseModel):
    """Structured event emitted during an agent or workflow run."""

    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    run_id: str
    event_type: EventType
    agent: str
    payload: dict[str, Any] = Field(default_factory=dict)


EventHandler = Callable[[Event], Awaitable[None]]


def redact_secrets(value: Any) -> Any:
    """Recursively redact sensitive keys and token-like substrings."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if key_str.lower() in _SENSITIVE_KEYS:
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = redact_secrets(item)
        return cleaned
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, tuple):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        text = value
        for pattern in _TOKEN_PATTERNS:
            if pattern.groups == 1:
                text = pattern.sub(r"\1[REDACTED]", text)
            else:
                text = pattern.sub("[REDACTED]", text)
        return text
    return value


def default_traces_dir() -> Path:
    """Return the configured directory for JSONL trace files."""
    override = os.environ.get("AGENTFORGE_TRACES_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".agentforge" / "traces"


class EventBus:
    """Async publish-subscribe bus for run events."""

    def __init__(self) -> None:
        self._handlers: list[EventHandler] = []

    def subscribe(self, handler: EventHandler) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def unsubscribe(self, handler: EventHandler) -> None:
        if handler in self._handlers:
            self._handlers.remove(handler)

    async def emit(self, event: Event) -> None:
        for handler in list(self._handlers):
            await handler(event)


class JsonlTracer:
    """Event subscriber that persists one redacted JSONL file per run."""

    def __init__(self, traces_dir: Path | None = None) -> None:
        self.traces_dir = traces_dir if traces_dir is not None else default_traces_dir()

    def trace_path(self, run_id: str) -> Path:
        safe_id = re.sub(r"[^A-Za-z0-9_.-]", "_", run_id)
        return self.traces_dir / f"{safe_id}.jsonl"

    async def __call__(self, event: Event) -> None:
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        safe_event = event.model_copy(update={"payload": redact_secrets(event.payload)})
        line = json.dumps(safe_event.model_dump(), ensure_ascii=False)
        with self.trace_path(event.run_id).open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def list_traces(self) -> list[str]:
        if not self.traces_dir.exists():
            return []
        files = sorted(
            self.traces_dir.glob("*.jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return [p.stem for p in files]

    def load_trace(self, run_id: str) -> list[Event]:
        path = self.trace_path(run_id)
        if not path.exists():
            raise FileNotFoundError(f"Trace '{run_id}' not found at {path}.")
        events: list[Event] = []
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            events.append(Event.model_validate_json(line))
        return events

    def delete_trace(self, run_id: str) -> bool:
        path = self.trace_path(run_id)
        if not path.exists():
            return False
        path.unlink()
        return True


def format_trace_markdown(events: list[Event]) -> str:
    """Render a trace as a Markdown table with one row per event."""

    def cell(text: str) -> str:
        text = html.escape(text, quote=False).replace("\\", "\\\\").replace("|", r"\|")
        return "<br>".join(text.splitlines())

    rows = ["| Timestamp | Event | Agent | Details |", "| --- | --- | --- | --- |"]
    for event in events:
        details = json.dumps(redact_secrets(event.payload), ensure_ascii=False)
        fields = (event.timestamp, event.event_type, event.agent, details)
        rows.append("| " + " | ".join(cell(field) for field in fields) + " |")
    return "\n".join(rows) + "\n"
