"""Exception hierarchy for AgentForge."""


class AgentForgeError(Exception):
    """Base exception for all AgentForge errors."""


class ConfigError(AgentForgeError):
    """Raised when configuration loading or validation fails."""


class ProviderError(AgentForgeError):
    """Raised when an LLM provider request fails or returns an invalid response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        body: str = "",
    ) -> None:
        self.status_code = status_code
        self.body = body
        detail = message
        if status_code is not None:
            detail = f"{detail} (status {status_code})"
        if body:
            detail = f"{detail}: {body}"
        super().__init__(detail)


class ToolError(AgentForgeError):
    """Raised when tool registration, schema generation, or execution fails."""


class SandboxError(ToolError):
    """Raised when a tool attempts to access a path or command outside policy."""


class MemoryError(AgentForgeError):
    """Raised when long-term or short-term memory operations fail."""


class PlanError(AgentForgeError):
    """Raised when planning or plan validation fails."""


class WorkflowError(AgentForgeError):
    """Raised when a multi-agent workflow configuration or run fails."""
