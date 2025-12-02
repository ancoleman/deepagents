"""Configuration, constants, and model creation for the CLI."""

import os
import re
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

import dotenv
from langchain_core.language_models import BaseChatModel
from rich.console import Console

dotenv.load_dotenv()

# Color scheme
COLORS = {
    "primary": "#10b981",
    "dim": "#6b7280",
    "user": "#ffffff",
    "agent": "#10b981",
    "thinking": "#34d399",
    "tool": "#fbbf24",
}

# ASCII art banner
DEEP_AGENTS_ASCII = """
 ██████╗  ███████╗ ███████╗ ██████╗
 ██╔══██╗ ██╔════╝ ██╔════╝ ██╔══██╗
 ██║  ██║ █████╗   █████╗   ██████╔╝
 ██║  ██║ ██╔══╝   ██╔══╝   ██╔═══╝
 ██████╔╝ ███████╗ ███████╗ ██║
 ╚═════╝  ╚══════╝ ╚══════╝ ╚═╝

  █████╗   ██████╗  ███████╗ ███╗   ██╗ ████████╗ ███████╗
 ██╔══██╗ ██╔════╝  ██╔════╝ ████╗  ██║ ╚══██╔══╝ ██╔════╝
 ███████║ ██║  ███╗ █████╗   ██╔██╗ ██║    ██║    ███████╗
 ██╔══██║ ██║   ██║ ██╔══╝   ██║╚██╗██║    ██║    ╚════██║
 ██║  ██║ ╚██████╔╝ ███████╗ ██║ ╚████║    ██║    ███████║
 ╚═╝  ╚═╝  ╚═════╝  ╚══════╝ ╚═╝  ╚═══╝    ╚═╝    ╚══════╝
"""

# Interactive commands
COMMANDS = {
    "clear": "Clear screen and reset conversation",
    "help": "Show help information",
    "model": "Show current model or switch models (/model, /model list, /model <name>)",
    "tokens": "Show token usage for current session",
    "quit": "Exit the CLI",
    "exit": "Exit the CLI",
}

# Available models by provider
AVAILABLE_MODELS = {
    "anthropic": [
        "claude-sonnet-4-5-20250929",
        "claude-haiku-4-5-20250929",
        "claude-opus-4-5-20250929",
    ],
    "openai": [
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4-turbo",
        "o1",
        "o1-mini",
        "o3-mini",
    ],
    "google": [
        "gemini-2.0-flash",
        "gemini-2.0-flash-lite",
        "gemini-1.5-pro",
        "gemini-1.5-flash",
    ],
}

# Model aliases for convenience (maps short name -> full model name)
MODEL_ALIASES = {
    # Anthropic aliases
    "sonnet": "claude-sonnet-4-5-20250929",
    "haiku": "claude-haiku-4-5-20250929",
    "opus": "claude-opus-4-5-20250929",
    "claude-sonnet": "claude-sonnet-4-5-20250929",
    "claude-haiku": "claude-haiku-4-5-20250929",
    "claude-opus": "claude-opus-4-5-20250929",
    # OpenAI aliases
    "gpt4": "gpt-4o",
    "gpt4o": "gpt-4o",
    "gpt-4": "gpt-4o",
    # Google aliases
    "gemini": "gemini-2.0-flash",
    "gemini-flash": "gemini-2.0-flash",
    "gemini-pro": "gemini-1.5-pro",
}

# Default models per provider
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-5-20250929",
    "openai": "gpt-4o",
    "google": "gemini-2.0-flash",
}


def resolve_model_name(model_input: str) -> str:
    """Resolve a model name or alias to the full model name.

    Args:
        model_input: Model name or alias (e.g., "haiku", "claude-haiku-4-5-20250929")

    Returns:
        Full model name
    """
    # Check if it's an alias first
    if model_input.lower() in MODEL_ALIASES:
        return MODEL_ALIASES[model_input.lower()]
    # Return as-is (might be a full model name or custom model)
    return model_input


def get_provider_for_model(model_name: str) -> str | None:
    """Determine which provider a model belongs to.

    Args:
        model_name: Full model name

    Returns:
        Provider name ("anthropic", "openai", "google") or None if unknown
    """
    resolved = resolve_model_name(model_name)

    # Check each provider's model list
    for provider, models in AVAILABLE_MODELS.items():
        if resolved in models:
            return provider

    # Infer from model name patterns
    if resolved.startswith("claude"):
        return "anthropic"
    if resolved.startswith(("gpt", "o1", "o3")):
        return "openai"
    if resolved.startswith("gemini"):
        return "google"

    return None


# Maximum argument length for display
MAX_ARG_LENGTH = 150

# Agent configuration
config = {"recursion_limit": 1000}

# Rich console instance
console = Console(highlight=False)


def _find_project_root(start_path: Path | None = None) -> Path | None:
    """Find the project root by looking for .git directory.

    Walks up the directory tree from start_path (or cwd) looking for a .git
    directory, which indicates the project root.

    Args:
        start_path: Directory to start searching from. Defaults to current working directory.

    Returns:
        Path to the project root if found, None otherwise.
    """
    current = Path(start_path or Path.cwd()).resolve()

    # Walk up the directory tree
    for parent in [current, *list(current.parents)]:
        git_dir = parent / ".git"
        if git_dir.exists():
            return parent

    return None


def _find_project_agent_md(project_root: Path) -> list[Path]:
    """Find project-specific agent.md file(s).

    Checks two locations and returns ALL that exist:
    1. project_root/.deepagents/agent.md
    2. project_root/agent.md

    Both files will be loaded and combined if both exist.

    Args:
        project_root: Path to the project root directory.

    Returns:
        List of paths to project agent.md files (may contain 0, 1, or 2 paths).
    """
    paths = []

    # Check .deepagents/agent.md (preferred)
    deepagents_md = project_root / ".deepagents" / "agent.md"
    if deepagents_md.exists():
        paths.append(deepagents_md)

    # Check root agent.md (fallback, but also include if both exist)
    root_md = project_root / "agent.md"
    if root_md.exists():
        paths.append(root_md)

    return paths


@dataclass
class Settings:
    """Global settings and environment detection for deepagents-cli.

    This class is initialized once at startup and provides access to:
    - Available models and API keys
    - Current project information
    - Tool availability (e.g., Tavily)
    - File system paths

    Attributes:
        project_root: Current project root directory (if in a git project)

        openai_api_key: OpenAI API key if available
        anthropic_api_key: Anthropic API key if available
        tavily_api_key: Tavily API key if available
    """

    # API keys
    openai_api_key: str | None
    anthropic_api_key: str | None
    google_api_key: str | None
    tavily_api_key: str | None

    # Project information
    project_root: Path | None

    @classmethod
    def from_environment(cls, *, start_path: Path | None = None) -> "Settings":
        """Create settings by detecting the current environment.

        Args:
            start_path: Directory to start project detection from (defaults to cwd)

        Returns:
            Settings instance with detected configuration
        """
        # Detect API keys
        openai_key = os.environ.get("OPENAI_API_KEY")
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        google_key = os.environ.get("GOOGLE_API_KEY")
        tavily_key = os.environ.get("TAVILY_API_KEY")

        # Detect project
        project_root = _find_project_root(start_path)

        return cls(
            openai_api_key=openai_key,
            anthropic_api_key=anthropic_key,
            google_api_key=google_key,
            tavily_api_key=tavily_key,
            project_root=project_root,
        )

    @property
    def has_openai(self) -> bool:
        """Check if OpenAI API key is configured."""
        return self.openai_api_key is not None

    @property
    def has_anthropic(self) -> bool:
        """Check if Anthropic API key is configured."""
        return self.anthropic_api_key is not None

    @property
    def has_google(self) -> bool:
        """Check if Google API key is configured."""
        return self.google_api_key is not None

    @property
    def has_tavily(self) -> bool:
        """Check if Tavily API key is configured."""
        return self.tavily_api_key is not None

    @property
    def has_project(self) -> bool:
        """Check if currently in a git project."""
        return self.project_root is not None

    @property
    def user_deepagents_dir(self) -> Path:
        """Get the base user-level .deepagents directory.

        Returns:
            Path to ~/.deepagents
        """
        return Path.home() / ".deepagents"

    def get_user_agent_md_path(self, agent_name: str) -> Path:
        """Get user-level agent.md path for a specific agent.

        Returns path regardless of whether the file exists.

        Args:
            agent_name: Name of the agent

        Returns:
            Path to ~/.deepagents/{agent_name}/agent.md
        """
        return Path.home() / ".deepagents" / agent_name / "agent.md"

    def get_project_agent_md_path(self) -> Path | None:
        """Get project-level agent.md path.

        Returns path regardless of whether the file exists.

        Returns:
            Path to {project_root}/.deepagents/agent.md, or None if not in a project
        """
        if not self.project_root:
            return None
        return self.project_root / ".deepagents" / "agent.md"

    @staticmethod
    def _is_valid_agent_name(agent_name: str) -> bool:
        """Validate prevent invalid filesystem paths and security issues."""
        if not agent_name or not agent_name.strip():
            return False
        # Allow only alphanumeric, hyphens, underscores, and whitespace
        return bool(re.match(r"^[a-zA-Z0-9_\-\s]+$", agent_name))

    def get_agent_dir(self, agent_name: str) -> Path:
        """Get the global agent directory path.

        Args:
            agent_name: Name of the agent

        Returns:
            Path to ~/.deepagents/{agent_name}
        """
        if not self._is_valid_agent_name(agent_name):
            msg = (
                f"Invalid agent name: {agent_name!r}. "
                "Agent names can only contain letters, numbers, hyphens, underscores, and spaces."
            )
            raise ValueError(msg)
        return Path.home() / ".deepagents" / agent_name

    def ensure_agent_dir(self, agent_name: str) -> Path:
        """Ensure the global agent directory exists and return its path.

        Args:
            agent_name: Name of the agent

        Returns:
            Path to ~/.deepagents/{agent_name}
        """
        if not self._is_valid_agent_name(agent_name):
            msg = (
                f"Invalid agent name: {agent_name!r}. "
                "Agent names can only contain letters, numbers, hyphens, underscores, and spaces."
            )
            raise ValueError(msg)
        agent_dir = self.get_agent_dir(agent_name)
        agent_dir.mkdir(parents=True, exist_ok=True)
        return agent_dir

    def ensure_project_deepagents_dir(self) -> Path | None:
        """Ensure the project .deepagents directory exists and return its path.

        Returns:
            Path to project .deepagents directory, or None if not in a project
        """
        if not self.project_root:
            return None

        project_deepagents_dir = self.project_root / ".deepagents"
        project_deepagents_dir.mkdir(parents=True, exist_ok=True)
        return project_deepagents_dir

    def get_user_skills_dir(self, agent_name: str) -> Path:
        """Get user-level skills directory path for a specific agent.

        Args:
            agent_name: Name of the agent

        Returns:
            Path to ~/.deepagents/{agent_name}/skills/
        """
        return self.get_agent_dir(agent_name) / "skills"

    def ensure_user_skills_dir(self, agent_name: str) -> Path:
        """Ensure user-level skills directory exists and return its path.

        Args:
            agent_name: Name of the agent

        Returns:
            Path to ~/.deepagents/{agent_name}/skills/
        """
        skills_dir = self.get_user_skills_dir(agent_name)
        skills_dir.mkdir(parents=True, exist_ok=True)
        return skills_dir

    def get_project_skills_dir(self) -> Path | None:
        """Get project-level skills directory path.

        Returns:
            Path to {project_root}/.deepagents/skills/, or None if not in a project
        """
        if not self.project_root:
            return None
        return self.project_root / ".deepagents" / "skills"

    def ensure_project_skills_dir(self) -> Path | None:
        """Ensure project-level skills directory exists and return its path.

        Returns:
            Path to {project_root}/.deepagents/skills/, or None if not in a project
        """
        if not self.project_root:
            return None
        skills_dir = self.get_project_skills_dir()
        skills_dir.mkdir(parents=True, exist_ok=True)
        return skills_dir


# Global settings instance (initialized once)
settings = Settings.from_environment()


def list_available_models() -> dict[str, list[str]]:
    """Get available models grouped by provider (only for configured providers).

    Returns:
        Dict mapping provider name to list of available models
    """
    available = {}
    if settings.has_anthropic:
        available["anthropic"] = AVAILABLE_MODELS["anthropic"]
    if settings.has_openai:
        available["openai"] = AVAILABLE_MODELS["openai"]
    if settings.has_google:
        available["google"] = AVAILABLE_MODELS["google"]
    return available


class SessionState:
    """Holds mutable session state (auto-approve mode, model, etc)."""

    def __init__(
        self,
        auto_approve: bool = False,
        no_splash: bool = False,
        model_name: str | None = None,
    ) -> None:
        self.auto_approve = auto_approve
        self.no_splash = no_splash
        self.exit_hint_until: float | None = None
        self.exit_hint_handle = None
        self.thread_id = str(uuid.uuid4())
        # Model tracking - will be set after model creation
        self._model_name: str | None = None
        self._provider: str | None = None
        # Use setter to properly set provider
        if model_name:
            self.model_name = model_name

    @property
    def model_name(self) -> str | None:
        """Get the current model name."""
        return self._model_name

    @model_name.setter
    def model_name(self, value: str) -> None:
        """Set the current model name and update provider."""
        self._model_name = value
        self._provider = get_provider_for_model(value)

    @property
    def provider(self) -> str | None:
        """Get the current provider name."""
        return self._provider

    def toggle_auto_approve(self) -> bool:
        """Toggle auto-approve and return new state."""
        self.auto_approve = not self.auto_approve
        return self.auto_approve


def get_default_coding_instructions() -> str:
    """Get the default coding agent instructions.

    These are the immutable base instructions that cannot be modified by the agent.
    Long-term memory (agent.md) is handled separately by the middleware.
    """
    default_prompt_path = Path(__file__).parent / "default_agent_prompt.md"
    return default_prompt_path.read_text()


def create_model(
    model_name: str | None = None, *, quiet: bool = False
) -> tuple[BaseChatModel, str]:
    """Create a model instance, optionally with a specific model name.

    Args:
        model_name: Optional model name or alias (e.g., "haiku", "claude-opus-4-5-20250929").
                   If provided, determines the provider. If not, uses environment defaults.
        quiet: If True, suppress the "Using model" message.

    Returns:
        Tuple of (ChatModel instance, resolved model name)

    Raises:
        SystemExit if no API key is configured for the required provider
        ValueError if model requires a provider without configured API key
    """
    # Resolve alias to full model name
    resolved_name = resolve_model_name(model_name) if model_name else None

    # Determine provider from model name or fall back to available providers
    if resolved_name:
        provider = get_provider_for_model(resolved_name)
        if provider:
            # Verify API key is available for this provider
            if provider == "anthropic" and not settings.has_anthropic:
                console.print(
                    f"[bold red]Error:[/bold red] Model '{resolved_name}' requires ANTHROPIC_API_KEY"
                )
                sys.exit(1)
            if provider == "openai" and not settings.has_openai:
                console.print(
                    f"[bold red]Error:[/bold red] Model '{resolved_name}' requires OPENAI_API_KEY"
                )
                sys.exit(1)
            if provider == "google" and not settings.has_google:
                console.print(
                    f"[bold red]Error:[/bold red] Model '{resolved_name}' requires GOOGLE_API_KEY"
                )
                sys.exit(1)
        else:
            # Unknown model - try to use it with any available provider
            # Prefer Anthropic > OpenAI > Google for unknown models
            if settings.has_anthropic:
                provider = "anthropic"
            elif settings.has_openai:
                provider = "openai"
            elif settings.has_google:
                provider = "google"
            else:
                console.print("[bold red]Error:[/bold red] No API key configured.")
                sys.exit(1)
    else:
        # No model specified - use default based on available providers
        provider = None

    # Create model based on provider
    if provider == "openai" or (provider is None and settings.has_openai):
        from langchain_openai import ChatOpenAI

        final_name = resolved_name or os.environ.get("OPENAI_MODEL", DEFAULT_MODELS["openai"])
        if not quiet:
            console.print(f"[dim]Using OpenAI model: {final_name}[/dim]")
        return ChatOpenAI(model=final_name), final_name

    if provider == "anthropic" or (provider is None and settings.has_anthropic):
        from langchain_anthropic import ChatAnthropic

        final_name = resolved_name or os.environ.get(
            "ANTHROPIC_MODEL", DEFAULT_MODELS["anthropic"]
        )
        if not quiet:
            console.print(f"[dim]Using Anthropic model: {final_name}[/dim]")
        return (
            ChatAnthropic(
                model_name=final_name,
                max_tokens=20_000,  # type: ignore[arg-type]
            ),
            final_name,
        )

    if provider == "google" or (provider is None and settings.has_google):
        from langchain_google_genai import ChatGoogleGenerativeAI

        final_name = resolved_name or os.environ.get("GOOGLE_MODEL", DEFAULT_MODELS["google"])
        if not quiet:
            console.print(f"[dim]Using Google Gemini model: {final_name}[/dim]")
        return (
            ChatGoogleGenerativeAI(
                model=final_name,
                temperature=0,
                max_tokens=None,
            ),
            final_name,
        )

    console.print("[bold red]Error:[/bold red] No API key configured.")
    console.print("\nPlease set one of the following environment variables:")
    console.print("  - OPENAI_API_KEY     (for OpenAI models like gpt-4o)")
    console.print("  - ANTHROPIC_API_KEY  (for Claude models)")
    console.print("  - GOOGLE_API_KEY     (for Google Gemini models)")
    console.print("\nExample:")
    console.print("  export ANTHROPIC_API_KEY=your_api_key_here")
    console.print("\nOr add it to your .env file.")
    sys.exit(1)
