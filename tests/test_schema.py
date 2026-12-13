"""Tests for JSON Schema generation from Python type hints and Google docstrings."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel

from agentforge.tools.schema import build_parameters_schema


class Color(Enum):
    RED = "red"
    BLUE = "blue"


class Item(BaseModel):
    title: str
    count: int


def test_schema_supports_common_types_and_docstrings() -> None:
    def sample(
        name: str,
        age: int,
        score: float,
        active: bool,
        tags: list[str],
        meta: dict[str, str],
        mode: Literal["fast", "slow"],
        color: Color,
        item: Item,
        note: str | None = None,
    ) -> str:
        """Run a sample tool.

        Args:
            name: User name.
            age: Age in years.
            note: Optional note.
        """
        return name

    schema, _model = build_parameters_schema(sample)
    props = schema["properties"]
    assert props["name"]["type"] == "string"
    assert props["name"]["description"] == "User name."
    assert props["age"]["type"] == "integer"
    assert props["score"]["type"] == "number"
    assert props["active"]["type"] == "boolean"
    assert props["tags"]["type"] == "array"
    assert props["meta"]["type"] == "object"
    assert props["mode"]["enum"] == ["fast", "slow"]
    assert "$defs" in schema or "enum" in props["color"]
    assert "note" not in schema.get("required", [])
    assert "name" in schema.get("required", [])
