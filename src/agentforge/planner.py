"""Planner and dependency-ordered Executor with replanning and synthesis."""

import asyncio
import json
import re
import uuid

from pydantic import BaseModel, Field, ValidationError

from agentforge.agent import Agent
from agentforge.errors import PlanError
from agentforge.events import Event, EventBus, EventType
from agentforge.providers.base import Provider
from agentforge.types import Message, RunResult, ToolSpec, Usage

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


class PlanStep(BaseModel):
    """A single step in an execution plan."""

    id: str
    goal: str
    depends_on: list[str] = Field(default_factory=list)
    expected_output: str = ""


class Plan(BaseModel):
    """A directed acyclic graph of steps produced by the Planner."""

    steps: list[PlanStep] = Field(min_length=1)

    def validate_dag(self) -> None:
        """Verify unique step ids, valid dependencies, and absence of cycles."""
        ids: set[str] = set()
        for step in self.steps:
            if step.id in ids:
                raise PlanError(f"Duplicate step id '{step.id}' in plan.")
            ids.add(step.id)

        adj: dict[str, list[str]] = {}
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in ids:
                    raise PlanError(f"Step '{step.id}' depends on unknown step '{dep}'.")
            adj[step.id] = list(step.depends_on)

        state: dict[str, int] = {}  # 1 = visiting, 2 = visited

        def visit(node: str) -> None:
            cur = state.get(node, 0)
            if cur == 1:
                raise PlanError(f"Cyclic dependency detected involving step '{node}'.")
            if cur == 2:
                return
            state[node] = 1
            for dep in adj[node]:
                visit(dep)
            state[node] = 2

        for step_id in ids:
            visit(step_id)


def _extract_json(text: str) -> str:
    match = _FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


class Planner:
    """Asks the model for a strict JSON plan validated against Plan."""

    def __init__(
        self,
        provider: Provider,
        *,
        model: str,
        event_bus: EventBus | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.event_bus = event_bus

    async def create_plan(
        self,
        task: str,
        *,
        available_tools: list[ToolSpec] | None = None,
        failure_context: str | None = None,
        trace_id: str = "",
        agent_name: str = "planner",
    ) -> tuple[Plan, Usage]:
        """Generate and validate a DAG plan, retrying once on invalid JSON."""
        tool_list = ", ".join(spec.name for spec in (available_tools or [])) or "(none)"
        system_prompt = (
            "You are a task planner. Return ONLY a JSON object matching:\n"
            '{"steps": [{"id": "s1", "goal": "...", "depends_on": [], "expected_output": "..."}]}\n'
            f"Available tools: {tool_list}. Do not include markdown prose outside JSON."
        )
        user_content = f"Task: {task}"
        if failure_context:
            user_content += f"\n\nPrevious attempt failed:\n{failure_context}\nRevise the plan."

        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_content),
        ]
        total_usage = Usage()
        last_error = ""

        for attempt in range(2):
            response = await self.provider.complete(messages, model=self.model, temperature=0.0)
            total_usage = total_usage + response.usage
            raw_json = _extract_json(response.message.content)
            try:
                data = json.loads(raw_json)
                plan = Plan.model_validate(data)
                plan.validate_dag()
            except (json.JSONDecodeError, ValidationError, PlanError) as exc:
                last_error = str(exc)
                if attempt == 0:
                    messages.append(response.message)
                    messages.append(
                        Message(
                            role="user",
                            content=(
                                f"Plan validation failed: {last_error}. Return only corrected JSON."
                            ),
                        )
                    )
                    continue
                raise PlanError(f"Planner failed to produce a valid plan: {last_error}") from exc

            if self.event_bus is not None and trace_id:
                await self.event_bus.emit(
                    Event(
                        run_id=trace_id,
                        event_type="plan_created",
                        agent=agent_name,
                        payload={
                            "step_count": len(plan.steps),
                            "steps": [step.model_dump() for step in plan.steps],
                        },
                    )
                )
            return plan, total_usage

        raise PlanError(f"Planner failed to produce a valid plan: {last_error}")


class Executor:
    """Executes a Plan DAG using scoped Agent runs with bounded parallelism."""

    def __init__(
        self,
        agent: Agent,
        *,
        planner: Planner | None = None,
        max_replans: int = 2,
        max_parallel_steps: int = 3,
        event_bus: EventBus | None = None,
    ) -> None:
        self.agent = agent
        self.event_bus = event_bus or agent.event_bus
        self.planner = planner or Planner(
            agent.provider,
            model=agent.model,
            event_bus=self.event_bus,
        )
        self.max_replans = max_replans
        self.max_parallel_steps = max(1, max_parallel_steps)

    async def _emit(self, run_id: str, event_type: EventType, payload: dict[str, object]) -> None:
        if self.event_bus is None:
            return
        await self.event_bus.emit(
            Event(run_id=run_id, event_type=event_type, agent=self.agent.name, payload=payload)
        )

    async def _run_step(
        self,
        task: str,
        step: PlanStep,
        outputs: dict[str, str],
        *,
        run_id: str,
        semaphore: asyncio.Semaphore,
    ) -> tuple[PlanStep, RunResult]:
        async with semaphore:
            await self._emit(
                run_id,
                "plan_step_started",
                {"step_id": step.id, "goal": step.goal},
            )
            dep_lines = [f"[{dep}]: {outputs[dep]}" for dep in step.depends_on if dep in outputs]
            dep_block = "\n".join(dep_lines) if dep_lines else "(none)"
            prompt = (
                f"Overall task: {task}\n"
                f"Current step ({step.id}): {step.goal}\n"
                f"Expected output: {step.expected_output}\n"
                f"Dependency outputs:\n{dep_block}"
            )
            result = await self.agent.run(prompt, trace_id=run_id)
            ok = result.stop_reason == "completed"
            await self._emit(
                run_id,
                "plan_step_finished",
                {"step_id": step.id, "stop_reason": result.stop_reason, "ok": ok},
            )
            return step, result

    async def run(self, task: str, *, trace_id: str | None = None) -> RunResult:
        """Plan, execute steps in dependency order, replan on failure, and synthesize."""
        run_id = trace_id or uuid.uuid4().hex[:12]
        total_usage = Usage()
        total_steps = 0
        failure_context: str | None = None
        outputs: dict[str, str] = {}
        semaphore = asyncio.Semaphore(self.max_parallel_steps)

        for replan_idx in range(self.max_replans + 1):
            plan, plan_usage = await self.planner.create_plan(
                task,
                available_tools=self.agent.tools.specs(),
                failure_context=failure_context,
                trace_id=run_id,
                agent_name=self.agent.name,
            )
            total_usage = total_usage + plan_usage
            pending = {step.id: step for step in plan.steps}
            failed: list[tuple[PlanStep, RunResult]] = []
            outputs = {}

            while pending:
                ready = [
                    step
                    for step in pending.values()
                    if all(dep in outputs for dep in step.depends_on)
                ]
                if not ready:
                    raise PlanError("Execution stalled: no plan steps are ready to run.")
                results = await asyncio.gather(
                    *(
                        self._run_step(task, step, outputs, run_id=run_id, semaphore=semaphore)
                        for step in ready
                    )
                )
                for step, result in results:
                    total_usage = total_usage + result.usage
                    total_steps += result.steps
                    pending.pop(step.id, None)
                    if result.stop_reason == "completed":
                        outputs[step.id] = result.output
                    else:
                        failed.append((step, result))
                if failed:
                    break

            if not failed:
                synthesis_prompt = [
                    Message(
                        role="system",
                        content=(
                            "Synthesize a clear, concise final answer to the task using the "
                            "completed step outputs."
                        ),
                    ),
                    Message(
                        role="user",
                        content=(
                            f"Task: {task}\n\nStep outputs:\n"
                            + "\n\n".join(
                                f"### {step.id}: {step.goal}\n{outputs[step.id]}"
                                for step in plan.steps
                                if step.id in outputs
                            )
                        ),
                    ),
                ]
                synthesis = await self.agent.provider.complete(
                    synthesis_prompt,
                    model=self.agent.model,
                    temperature=0.0,
                )
                total_usage = total_usage + synthesis.usage
                total_steps += 1
                return RunResult(
                    output=synthesis.message.content,
                    steps=total_steps,
                    usage=total_usage,
                    trace_id=run_id,
                    stop_reason="completed",
                )

            step_obj, res_obj = failed[0]
            failure_context = (
                f"Step '{step_obj.id}' ({step_obj.goal}) ended with "
                f"stop_reason={res_obj.stop_reason}: {res_obj.output}"
            )
            if replan_idx >= self.max_replans:
                return RunResult(
                    output=(
                        f"Planned run failed after {replan_idx + 1} attempt(s): {failure_context}"
                    ),
                    steps=total_steps,
                    usage=total_usage,
                    trace_id=run_id,
                    stop_reason=res_obj.stop_reason,
                )

        raise PlanError("Planned execution exhausted without returning a result.")
