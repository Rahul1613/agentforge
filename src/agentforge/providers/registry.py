"""Factory mapping provider names and configs to provider instances."""

import httpx

from agentforge.config import ProviderConfig
from agentforge.errors import ConfigError
from agentforge.providers.anthropic import AnthropicProvider
from agentforge.providers.base import Provider
from agentforge.providers.ollama import OllamaProvider
from agentforge.providers.openai_compat import OpenAICompatProvider


def create_provider(
    config: str | ProviderConfig,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Provider:
    """Construct a provider from a name or ProviderConfig."""
    cfg = ProviderConfig(name=config) if isinstance(config, str) else config
    name = cfg.name.lower()

    if name in {"openai_compat", "openai"}:
        return OpenAICompatProvider(
            base_url=cfg.base_url or "https://api.openai.com/v1",
            api_key_env=cfg.api_key_env or "OPENAI_API_KEY",
            timeout_seconds=cfg.timeout_seconds,
            max_retries=cfg.max_retries,
            transport=transport,
        )
    if name == "anthropic":
        return AnthropicProvider(
            base_url=cfg.base_url or "https://api.anthropic.com",
            api_key_env=cfg.api_key_env or "ANTHROPIC_API_KEY",
            timeout_seconds=cfg.timeout_seconds,
            max_retries=cfg.max_retries,
            transport=transport,
        )
    if name == "ollama":
        return OllamaProvider(
            host=cfg.base_url,
            timeout_seconds=cfg.timeout_seconds,
            max_retries=cfg.max_retries,
            transport=transport,
        )

    raise ConfigError(
        f"Unknown provider '{cfg.name}'. Supported providers: openai_compat, anthropic, ollama."
    )
