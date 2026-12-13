"""Tests for YAML config loading, validation, and secret rejection."""

from pathlib import Path

import pytest

from agentforge.config import load_agent_config, load_workflow_config, resolve_env_key
from agentforge.errors import ConfigError


def test_load_agent_config_valid(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agent.yaml"
    cfg_file.write_text(
        """
name: helper
provider:
  name: openai_compat
  api_key_env: OPENAI_API_KEY
model: gpt-4o-mini
system_prompt: Be helpful.
tools: [calc]
""",
        encoding="utf-8",
    )
    cfg = load_agent_config(cfg_file)
    assert cfg.name == "helper"
    assert cfg.model == "gpt-4o-mini"
    assert cfg.tools == ["calc"]


def test_load_agent_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_agent_config(tmp_path / "missing.yaml")


def test_load_agent_config_invalid_yaml_and_schema(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_agent_config(bad)

    missing_fields = tmp_path / "incomplete.yaml"
    missing_fields.write_text("name: only_name\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="model"):
        load_agent_config(missing_fields)


def test_rejects_raw_secret_key_field(tmp_path: Path) -> None:
    cfg_file = tmp_path / "secret.yaml"
    cfg_file.write_text(
        """
name: leaky
model: m
system_prompt: hi
provider:
  name: openai_compat
  api_key: some-value
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="raw secret"):
        load_agent_config(cfg_file)


def test_rejects_raw_secret_pattern_in_prompt(tmp_path: Path) -> None:
    cfg_file = tmp_path / "pattern.yaml"
    fake_key = "sk-" + ("a" * 24)
    cfg_file.write_text(
        f"""
name: leaky
model: m
system_prompt: "use {fake_key}"
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="OpenAI-style key"):
        load_agent_config(cfg_file)


def test_load_workflow_config_validates_entry_and_peers(tmp_path: Path) -> None:
    wf_bad_entry = tmp_path / "wf1.yaml"
    wf_bad_entry.write_text(
        """
name: w
entry: nobody
agents:
  a:
    name: a
    model: m
    system_prompt: hi
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="entry agent"):
        load_workflow_config(wf_bad_entry)

    wf_bad_peer = tmp_path / "wf2.yaml"
    wf_bad_peer.write_text(
        """
name: w
entry: a
agents:
  a:
    name: a
    model: m
    system_prompt: hi
    peers: [ghost]
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="unknown peer"):
        load_workflow_config(wf_bad_peer)


def test_resolve_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TEST_AGENTFORGE_KEY", raising=False)
    with pytest.raises(ConfigError, match="TEST_AGENTFORGE_KEY"):
        resolve_env_key("TEST_AGENTFORGE_KEY")
    assert resolve_env_key("TEST_AGENTFORGE_KEY", required=False) is None
    monkeypatch.setenv("TEST_AGENTFORGE_KEY", "ok-value")
    assert resolve_env_key("TEST_AGENTFORGE_KEY") == "ok-value"
