"""YAML configuration loading, validation, and environment key handling."""

import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from agentforge.errors import ConfigError

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("OpenAI-style key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Anthropic-style key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{16,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)


class LimitsConfig(BaseModel):
    """Execution limits enforced by an agent run."""

    max_steps: int = Field(default=12, ge=1)
    max_total_tokens: int = Field(default=50_000, ge=1)
    timeout_seconds: float = Field(default=120.0, gt=0)
    tool_timeout_seconds: float = Field(default=30.0, gt=0)
    max_tool_output_chars: int = Field(default=8_000, ge=100)


class MemoryConfig(BaseModel):
    """Short-term buffer and long-term SQLite memory settings."""

    short_term_budget: int = Field(default=12_000, ge=256)
    keep_last_turns: int = Field(default=4, ge=1)
    long_term: bool = False
    auto_recall: bool = False
    recall_limit: int = Field(default=5, ge=1)
    db_path: str | None = None


class ProviderConfig(BaseModel):
    """Provider connection settings referencing environment variable names only."""

    name: str
    base_url: str | None = None
    api_key_env: str | None = None
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=3, ge=1)


class AgentConfig(BaseModel):
    """Validated configuration for a single agent."""

    name: str
    description: str = ""
    provider: str | ProviderConfig = "openai_compat"
    model: str
    system_prompt: str
    tools: list[str] = Field(default_factory=list)
    mode: Literal["direct", "planned"] = "direct"
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    workspace: str | None = None
    allow_write: bool = False
    apply_changes: bool = False
    allow_private_http: bool = False
    allowed_commands: list[str] = Field(default_factory=list)
    max_replans: int = Field(default=2, ge=0)
    max_parallel_steps: int = Field(default=3, ge=1)


class WorkflowAgentConfig(AgentConfig):
    """Agent entry inside a multi-agent workflow."""

    peers: list[str] = Field(default_factory=list)


class WorkflowConfig(BaseModel):
    """Validated configuration for a multi-agent handoff workflow."""

    name: str
    entry: str
    max_handoffs: int = Field(default=6, ge=0)
    agents: dict[str, WorkflowAgentConfig]


def assert_no_raw_secrets(data: Any, *, source: str, path: str = "") -> None:
    """Reject configuration values that look like raw API keys or credentials."""
    if isinstance(data, dict):
        for key, value in data.items():
            key_str = str(key)
            next_path = f"{path}.{key_str}" if path else key_str
            lower = key_str.lower()
            if (
                lower in {"api_key", "apikey", "secret", "password"}
                and isinstance(value, str)
                and value.strip()
            ):
                raise ConfigError(
                    f"{source}: field '{next_path}' appears to hold a raw secret. "
                    "Use 'api_key_env' to reference an environment variable instead."
                )
            assert_no_raw_secrets(value, source=source, path=next_path)
    elif isinstance(data, list):
        for idx, item in enumerate(data):
            assert_no_raw_secrets(item, source=source, path=f"{path}[{idx}]")
    elif isinstance(data, str):
        for label, pattern in _SECRET_PATTERNS:
            if pattern.search(data):
                loc = path or "<root>"
                raise ConfigError(
                    f"{source}: field '{loc}' contains a string matching {label}. "
                    "Remove the raw key and pass it via an environment variable."
                )


def resolve_env_key(env_var: str, *, required: bool = True) -> str | None:
    """Read an API key from the named environment variable."""
    value = os.environ.get(env_var, "").strip()
    if not value and required:
        raise ConfigError(
            f"Environment variable '{env_var}' is not set. "
            f"Export {env_var} before calling this provider."
        )
    return value or None


def _load_yaml_dict(path: str | Path) -> tuple[Path, dict[str, Any]]:
    file_path = Path(path)
    if not file_path.exists():
        raise ConfigError(f"Config file not found: {file_path}. Check the path and try again.")
    try:
        raw_text = file_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw_text)
    except OSError as exc:
        raise ConfigError(f"Failed to read config file {file_path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {file_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError(f"{file_path}: expected a YAML mapping at the top level.")
    assert_no_raw_secrets(data, source=str(file_path))
    return file_path, data


def _format_validation_error(file_path: Path, exc: ValidationError) -> str:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err["loc"]) or "<root>"
        parts.append(f"{loc}: {err['msg']}")
    return f"Invalid config in {file_path}: " + "; ".join(parts)


def load_agent_config(path: str | Path) -> AgentConfig:
    """Load and validate an agent YAML file."""
    file_path, data = _load_yaml_dict(path)
    try:
        return AgentConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(file_path, exc)) from exc


def load_workflow_config(path: str | Path) -> WorkflowConfig:
    """Load and validate a workflow YAML file."""
    file_path, data = _load_yaml_dict(path)
    try:
        config = WorkflowConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(file_path, exc)) from exc

    if config.entry not in config.agents:
        raise ConfigError(
            f"{file_path}: entry agent '{config.entry}' is not defined under 'agents'."
        )
    for agent_name, agent_cfg in config.agents.items():
        for peer in agent_cfg.peers:
            if peer not in config.agents:
                raise ConfigError(
                    f"{file_path}: agent '{agent_name}' references unknown peer '{peer}'."
                )
    return config
