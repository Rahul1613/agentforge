"""Tests for Planner DAG validation, Executor execution, and replanning."""

import asyncio
import json

import pytest

from agentforge.agent import Agent
from agentforge.errors import PlanError
from agentforge.planner import Executor, Plan, Planner, PlanStep
from tests.fakes import ScriptedProvider, text_response


def test_plan_rejects_cycles_and_unknown_deps() -> None:
    cyclic = Plan(
        steps=[
            PlanStep(id="a", goal="A", depends_on=["b"]),
            PlanStep(id="b", goal="B", depends_on=["a"]),
        ]
    )
    with pytest.raises(PlanError, match="Cyclic"):
        cyclic.validate_dag()

    unknown = Plan(steps=[PlanStep(id="a", goal="A", depends_on=["missing"])])
    with pytest.raises(PlanError, match="unknown step"):
        unknown.validate_dag()


def test_planner_retries_once_on_invalid_json_and_executor_synthesizes() -> None:
    valid_plan = json.dumps(
        {
            "steps": [
                {"id": "s1", "goal": "Gather A", "depends_on": [], "expected_output": "A"},
                {"id": "s2", "goal": "Use A", "depends_on": ["s1"], "expected_output": "Final"},
            ]
        }
    )
    provider = ScriptedProvider(
        [
            text_response("not valid json"),
            text_response(valid_plan),
            text_response("Fact A"),
            text_response("Combined B"),
            text_response("Synthesized answer."),
        ]
    )
    agent = Agent(name="worker", provider=provider, model="scripted", system_prompt="sys")
    planner = Planner(provider, model="scripted")
    executor = Executor(agent, planner=planner, max_replans=1, max_parallel_steps=2)
    result = asyncio.run(executor.run("Do the task"))
    assert result.stop_reason == "completed"
    assert result.output == "Synthesized answer."
