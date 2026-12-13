"""Multi-agent workflow runner with peer handoffs and shared scratchpad."""

import uuid

from pydantic import BaseModel

from agentforge.agent import Agent, build_agent_from_config
from agentforge.config import WorkflowConfig
from agentforge.errors import WorkflowError
from agentforge.events import Event, EventBus
from agentforge.tools.decorator import tool
from agentforge.tools.registry import ToolRegistry
from agentforge.types import RunResult, Usage


class HandoffRequest(BaseModel):
    """Pending transfer from the active agent to an allowed peer."""

    target_agent: str
    reason: str
    context: str


class Workflow:
    """Coordinates multiple agents via explicit handoff and scratchpad tools."""

    def __init__(
        self,
        config: WorkflowConfig,
        *,
        agents: dict[str, Agent],
        event_bus: EventBus | None = None,
    ) -> None:
        if config.entry not in agents:
            raise WorkflowError(f"Entry agent '{config.entry}' is missing from workflow agents.")
        self.config = config
        self.agents = agents
        self.event_bus = event_bus

    def _make_workflow_tools(
        self,
        agent_name: str,
        peers: list[str],
        scratchpad: dict[str, str],
        pending: list[HandoffRequest],
        activity_counter: list[int],
    ) -> ToolRegistry:
        registry = ToolRegistry()

        @tool
        def read_scratchpad(key: str = "") -> str:
            """Read shared workflow scratchpad entries.

            Args:
                key: Optional entry key. Leave empty to read all keys.
            """
            activity_counter[0] += 1
            if not key:
                if not scratchpad:
                    return "(scratchpad is empty)"
                return "\n".join(f"{k}: {v}" for k, v in scratchpad.items())
            if key not in scratchpad:
                return f"Key '{key}' not found in scratchpad."
            return scratchpad[key]

        @tool
        def write_scratchpad(key: str, value: str) -> str:
            """Write a value to the shared workflow scratchpad.

            Args:
                key: Entry key.
                value: Value to store.
            """
            activity_counter[0] += 1
            scratchpad[key] = value
            return f"Updated scratchpad key '{key}'."

        registry.register(read_scratchpad)
        registry.register(write_scratchpad)

        if peers:
            allowed_peers = list(peers)
            peer_literal = ", ".join(allowed_peers)

            handoff_desc = (
                f"Transfer the task to an allowed peer agent ({peer_literal}).\n\n"
                "Args:\n"
                f"    agent: Target peer name. Allowed: {peer_literal}.\n"
                "    reason: Why you are handing off.\n"
                "    context: Summary of work completed and what the peer should do next.\n"
            )

            def _handoff_fn(agent: str, reason: str, context: str) -> str:
                if agent not in allowed_peers:
                    return (
                        f"Cannot hand off from '{agent_name}' to '{agent}'. "
                        f"Allowed peers: {peer_literal}."
                    )
                pending.append(HandoffRequest(target_agent=agent, reason=reason, context=context))
                return f"Handoff to '{agent}' queued. End your turn now."

            _handoff_fn.__name__ = "handoff"
            _handoff_fn.__doc__ = handoff_desc
            handoff = tool(_handoff_fn)

            registry.register(handoff)

        return registry

    async def run(self, task: str, *, trace_id: str | None = None) -> RunResult:
        """Run the workflow starting at the configured entry agent."""
        run_id = trace_id or uuid.uuid4().hex[:12]
        current_name = self.config.entry
        current_task = task
        scratchpad: dict[str, str] = {}
        total_usage = Usage()
        total_steps = 0
        handoff_count = 0
        history: list[tuple[str, str, int]] = []

        while True:
            agent = self.agents[current_name]
            agent_cfg = self.config.agents[current_name]
            pending: list[HandoffRequest] = []
            activity_counter = [0]
            extra = self._make_workflow_tools(
                current_name,
                agent_cfg.peers,
                scratchpad,
                pending,
                activity_counter,
            )

            result = await agent.run(current_task, extra_tools=extra, trace_id=run_id)
            total_usage = total_usage + result.usage
            total_steps += result.steps

            if not pending:
                return RunResult(
                    output=result.output,
                    steps=total_steps,
                    usage=total_usage,
                    trace_id=run_id,
                    stop_reason=result.stop_reason,
                )

            request = pending[-1]
            handoff_count += 1

            # Track (from, to, activity) to detect A->B->A->B loops with no progress.
            history.append((current_name, request.target_agent, activity_counter[0]))
            if len(history) >= 4:
                tail = history[-4:]
                no_activity = all(item[2] == 0 for item in tail)
                ping_pong = (
                    tail[0][0] == tail[1][1] == tail[2][0] == tail[3][1]
                    and tail[0][1] == tail[1][0] == tail[2][1] == tail[3][0]
                )
                if no_activity and ping_pong:
                    return RunResult(
                        output=(
                            f"Stopped: detected handoff ping-pong between '{tail[0][0]}' and "
                            f"'{tail[0][1]}' with no scratchpad progress."
                        ),
                        steps=total_steps,
                        usage=total_usage,
                        trace_id=run_id,
                        stop_reason="ping_pong",
                    )

            if self.event_bus is not None:
                await self.event_bus.emit(
                    Event(
                        run_id=run_id,
                        event_type="handoff",
                        agent=current_name,
                        payload={
                            "from_agent": current_name,
                            "to_agent": request.target_agent,
                            "reason": request.reason,
                            "handoff_count": handoff_count,
                        },
                    )
                )

            if handoff_count > self.config.max_handoffs:
                return RunResult(
                    output=(
                        f"Stopped: exceeded max_handoffs ({self.config.max_handoffs}) while "
                        f"handing off from '{current_name}' to '{request.target_agent}'."
                    ),
                    steps=total_steps,
                    usage=total_usage,
                    trace_id=run_id,
                    stop_reason="max_handoffs",
                )

            current_name = request.target_agent
            current_task = (
                f"Original task: {task}\n\n"
                f"Handoff from previous agent.\nReason: {request.reason}\n"
                f"Context:\n{request.context}"
            )


def build_workflow_from_config(
    config: WorkflowConfig,
    *,
    event_bus: EventBus | None = None,
) -> Workflow:
    """Build a Workflow and all member agents from a WorkflowConfig."""
    agents: dict[str, Agent] = {}
    for name, agent_cfg in config.agents.items():
        agents[name] = build_agent_from_config(agent_cfg, event_bus=event_bus)
    return Workflow(config, agents=agents, event_bus=event_bus)
