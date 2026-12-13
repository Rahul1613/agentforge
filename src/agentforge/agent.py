"""Agent tool-use loop with limits, concurrent tool calls, and loop detection."""

import asyncio
import json
import time
import uuid
from pathlib import Path

from agentforge.config import AgentConfig, LimitsConfig
from agentforge.events import Event, EventBus, EventType
from agentforge.memory.long_term import MemoryStore
from agentforge.memory.short_term import ConversationBuffer
from agentforge.providers.base import Provider
from agentforge.providers.registry import create_provider
from agentforge.tools.builtin import build_builtin_registry
from agentforge.tools.registry import ToolRegistry
from agentforge.types import Message, RunResult, StopReason, ToolCall, ToolResult, Usage


def _call_signature(calls: list[ToolCall]) -> str:
    items = [
        {"name": call.name, "args": call.arguments, "raw": call.raw_arguments}
        for call in calls
    ]
    return json.dumps(items, sort_keys=True, default=str)


class Agent:
    """Runs an LLM in a bounded tool-use loop."""

    def __init__(
        self,
        *,
        name: str,
        provider: Provider,
        model: str,
        system_prompt: str,
        tools: ToolRegistry | None = None,
        memory_store: MemoryStore | None = None,
        limits: LimitsConfig | None = None,
        short_term_budget: int = 12_000,
        keep_last_turns: int = 4,
        auto_recall: bool = False,
        recall_limit: int = 5,
        event_bus: EventBus | None = None,
    ) -> None:
        self.name = name
        self.provider = provider
        self.model = model
        self.system_prompt = system_prompt
        self.tools = tools or ToolRegistry()
        self.memory_store = memory_store
        self.limits = limits or LimitsConfig()
        self.short_term_budget = short_term_budget
        self.keep_last_turns = keep_last_turns
        self.auto_recall = auto_recall
        self.recall_limit = recall_limit
        self.event_bus = event_bus

    async def _emit(self, run_id: str, event_type: EventType, payload: dict[str, object]) -> None:
        if self.event_bus is None:
            return
        await self.event_bus.emit(
            Event(run_id=run_id, event_type=event_type, agent=self.name, payload=payload)
        )

    def _build_recalled_context(self, task: str) -> str | None:
        if not self.auto_recall or self.memory_store is None:
            return None
        matches = self.memory_store.search(task, agent=self.name, limit=self.recall_limit)
        if not matches:
            return None
        lines = ["Recalled notes from long-term memory:"]
        for item in matches:
            tag_str = f" [{', '.join(item.tags)}]" if item.tags else ""
            lines.append(f"- ({item.created_at[:10]}){tag_str} {item.text}")
        return "\n".join(lines)

    async def _run_tool_call(
        self,
        call: ToolCall,
        registry: ToolRegistry,
        *,
        run_id: str,
        step: int,
    ) -> ToolResult:
        await self._emit(
            run_id,
            "tool_call",
            {
                "step": step,
                "call_id": call.id,
                "name": call.name,
                "arguments": call.arguments,
            },
        )
        if not registry.has(call.name):
            result = ToolResult(
                call_id=call.id,
                name=call.name,
                content=f"Unknown tool '{call.name}'.",
                is_error=True,
            )
        else:
            tool = registry.get(call.name)
            result = await tool.execute(
                call,
                timeout_seconds=self.limits.tool_timeout_seconds,
                max_output_chars=self.limits.max_tool_output_chars,
            )
        await self._emit(
            run_id,
            "tool_result",
            {
                "step": step,
                "call_id": result.call_id,
                "name": result.name,
                "is_error": result.is_error,
                "output_chars": len(result.content),
                "content_preview": result.content[:240],
            },
        )
        return result

    async def _finish(
        self,
        *,
        run_id: str,
        output: str,
        steps: int,
        usage: Usage,
        stop_reason: StopReason,
    ) -> RunResult:
        await self._emit(
            run_id,
            "run_finished",
            {
                "stop_reason": stop_reason,
                "steps": steps,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "output_preview": output[:240],
            },
        )
        return RunResult(
            output=output,
            steps=steps,
            usage=usage,
            trace_id=run_id,
            stop_reason=stop_reason,
        )

    async def run(
        self,
        task: str,
        *,
        buffer: ConversationBuffer | None = None,
        extra_tools: ToolRegistry | None = None,
        trace_id: str | None = None,
    ) -> RunResult:
        """Execute the agent loop for a single task and return RunResult."""
        run_id = trace_id or uuid.uuid4().hex[:12]
        registry = self.tools.merge(extra_tools) if extra_tools is not None else self.tools
        specs = registry.specs() or None

        conv = buffer or ConversationBuffer(
            token_budget=self.short_term_budget,
            keep_last_turns=self.keep_last_turns,
        )
        if not conv.messages:
            conv.append(Message(role="system", content=self.system_prompt))
        recalled = self._build_recalled_context(task)
        if recalled:
            conv.append(Message(role="system", content=recalled))
        conv.append(Message(role="user", content=task))

        await self._emit(run_id, "run_started", {"task": task, "mode": "direct"})

        total_usage = Usage()
        started_at = time.monotonic()
        last_signature: str | None = None
        repeat_count = 0
        correction_injected = False
        steps = 0

        for step in range(1, self.limits.max_steps + 1):
            elapsed = time.monotonic() - started_at
            remaining = self.limits.timeout_seconds - elapsed
            if remaining <= 0:
                await self._emit(
                    run_id,
                    "limit_hit",
                    {
                        "step": step,
                        "reason": "timeout",
                        "detail": f"Exceeded {self.limits.timeout_seconds}s wall-clock limit.",
                    },
                )
                return await self._finish(
                    run_id=run_id,
                    output=(
                        f"Stopped: wall-clock timeout ({self.limits.timeout_seconds}s) reached "
                        f"after {steps} step(s). Task may be incomplete."
                    ),
                    steps=steps,
                    usage=total_usage,
                    stop_reason="timeout",
                )

            if total_usage.total_tokens >= self.limits.max_total_tokens:
                await self._emit(
                    run_id,
                    "limit_hit",
                    {
                        "step": step,
                        "reason": "max_tokens",
                        "detail": (
                            f"Token usage {total_usage.total_tokens} reached "
                            f"limit {self.limits.max_total_tokens}."
                        ),
                    },
                )
                return await self._finish(
                    run_id=run_id,
                    output=(
                        f"Stopped: token limit ({self.limits.max_total_tokens}) reached "
                        f"after {steps} step(s). Task may be incomplete."
                    ),
                    steps=steps,
                    usage=total_usage,
                    stop_reason="max_tokens",
                )

            if conv.needs_compaction():
                await conv.compact(self.provider, model=self.model)

            steps = step
            await self._emit(
                run_id,
                "model_request",
                {
                    "step": step,
                    "model": self.model,
                    "message_count": len(conv.messages),
                    "tool_count": len(specs) if specs else 0,
                },
            )
            try:
                response = await asyncio.wait_for(
                    self.provider.complete(conv.messages, model=self.model, tools=specs),
                    timeout=remaining,
                )
            except TimeoutError:
                await self._emit(
                    run_id,
                    "limit_hit",
                    {
                        "step": step,
                        "reason": "timeout",
                        "detail": "Model request exceeded remaining wall-clock time.",
                    },
                )
                return await self._finish(
                    run_id=run_id,
                    output=(
                        f"Stopped: wall-clock timeout ({self.limits.timeout_seconds}s) reached "
                        f"during step {step}. Task may be incomplete."
                    ),
                    steps=steps,
                    usage=total_usage,
                    stop_reason="timeout",
                )

            total_usage = total_usage + response.usage
            conv.record_usage(response.usage)
            conv.append(response.message)
            await self._emit(
                run_id,
                "model_response",
                {
                    "step": step,
                    "stop_reason": response.stop_reason,
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "tool_calls": [c.name for c in response.message.tool_calls],
                },
            )

            tool_calls = response.message.tool_calls
            if not tool_calls:
                return await self._finish(
                    run_id=run_id,
                    output=response.message.content,
                    steps=steps,
                    usage=total_usage,
                    stop_reason="completed",
                )

            signature = _call_signature(tool_calls)
            if signature == last_signature:
                repeat_count += 1
            else:
                last_signature = signature
                repeat_count = 1
                correction_injected = False

            if repeat_count >= 3:
                if correction_injected:
                    await self._emit(
                        run_id,
                        "limit_hit",
                        {
                            "step": step,
                            "reason": "loop_detected",
                            "detail": "Repeated identical tool call after corrective prompt.",
                        },
                    )
                    return await self._finish(
                        run_id=run_id,
                        output=(
                            "Stopped: detected repeated identical tool calls after a corrective "
                            "prompt. Task may be incomplete."
                        ),
                        steps=steps,
                        usage=total_usage,
                        stop_reason="loop_detected",
                    )
                correction_injected = True
                for call in tool_calls:
                    conv.append(
                        Message(
                            role="tool",
                            tool_call_id=call.id,
                            name=call.name,
                            content=(
                                "Loop detected: you requested this exact tool call repeatedly. "
                                "Change your approach, use different arguments, or provide a final answer."
                            ),
                        )
                    )
                continue

            results = await asyncio.gather(
                *(
                    self._run_tool_call(call, registry, run_id=run_id, step=step)
                    for call in tool_calls
                )
            )
            for result in results:
                conv.append(
                    Message(
                        role="tool",
                        tool_call_id=result.call_id,
                        name=result.name,
                        content=result.content,
                    )
                )

        await self._emit(
            run_id,
            "limit_hit",
            {
                "step": steps,
                "reason": "max_steps",
                "detail": f"Reached max_steps={self.limits.max_steps}.",
            },
        )
        return await self._finish(
            run_id=run_id,
            output=(
                f"Stopped: reached maximum step limit ({self.limits.max_steps}) without a final "
                "answer. Task may be incomplete."
            ),
            steps=steps,
            usage=total_usage,
            stop_reason="max_steps",
        )


def build_agent_from_config(
    config: AgentConfig,
    *,
    provider: Provider | None = None,
    event_bus: EventBus | None = None,
    memory_store: MemoryStore | None = None,
) -> Agent:
    """Construct an Agent and its allowed tools from an AgentConfig."""
    resolved_provider = provider or create_provider(config.provider)
    store = memory_store
    if store is None and config.memory.long_term:
        store = MemoryStore(config.memory.db_path)

    workspace = Path(config.workspace).expanduser() if config.workspace else None
    all_tools = build_builtin_registry(
        workspace=workspace,
        allow_write=config.allow_write,
        allowed_commands=config.allowed_commands,
        allow_private_http=config.allow_private_http,
        memory_store=store,
        agent_name=config.name,
    )
    selected = all_tools.filter(config.tools) if config.tools else ToolRegistry()
    return Agent(
        name=config.name,
        provider=resolved_provider,
        model=config.model,
        system_prompt=config.system_prompt,
        tools=selected,
        memory_store=store,
        limits=config.limits,
        short_term_budget=config.memory.short_term_budget,
        keep_last_turns=config.memory.keep_last_turns,
        auto_recall=config.memory.auto_recall,
        recall_limit=config.memory.recall_limit,
        event_bus=event_bus,
    )
