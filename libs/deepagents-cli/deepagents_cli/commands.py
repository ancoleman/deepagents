"""Command handlers for slash commands and bash execution."""

import subprocess
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from .config import (
    AVAILABLE_MODELS,
    COLORS,
    DEEP_AGENTS_ASCII,
    MODEL_ALIASES,
    SessionState,
    console,
    list_available_models,
    resolve_model_name,
)
from .ui import TokenTracker, show_interactive_help


def handle_model_command(args: str, session_state: SessionState) -> str | None:
    """Handle the /model command.

    Args:
        args: Arguments after '/model ' (may be empty, 'list', or model name)
        session_state: Current session state

    Returns:
        New model name if switching, None otherwise
    """
    args = args.strip().lower()

    # /model - show current model
    if not args:
        model_name = session_state.model_name or "Not set"
        provider = session_state.provider or "Unknown"
        console.print()
        console.print(f"[bold]Current model:[/bold] {model_name}", style=COLORS["primary"])
        console.print(f"[dim]Provider: {provider.capitalize()}[/dim]")
        console.print()
        console.print("[dim]Use '/model list' to see available models[/dim]")
        console.print("[dim]Use '/model <name>' to switch models[/dim]")
        console.print()
        return None

    # /model list - show available models
    if args == "list":
        console.print()
        console.print("[bold]Available Models:[/bold]", style=COLORS["primary"])
        console.print()

        available = list_available_models()
        if not available:
            console.print("[yellow]No API keys configured. Set one of:[/yellow]")
            console.print("  ANTHROPIC_API_KEY, OPENAI_API_KEY, or GOOGLE_API_KEY")
            console.print()
            return None

        for provider, models in available.items():
            console.print(f"  [bold]{provider.capitalize()}:[/bold]")
            for model in models:
                # Find aliases for this model
                aliases = [alias for alias, target in MODEL_ALIASES.items() if target == model]
                if aliases:
                    alias_str = f" [dim](aliases: {', '.join(aliases)})[/dim]"
                else:
                    alias_str = ""
                # Mark current model
                if model == session_state.model_name:
                    console.print(f"    [green]● {model}{alias_str}[/green]")
                else:
                    console.print(f"    ○ {model}{alias_str}")
            console.print()

        console.print("[dim]Tip: Use aliases like 'haiku', 'opus', 'sonnet' for quick switching[/dim]")
        console.print("[dim]You can also use custom model names not in this list[/dim]")
        console.print()
        return None

    # /model <name> - switch to a different model
    # Resolve alias to full name
    new_model = resolve_model_name(args)

    # Check if it's the same model
    if new_model == session_state.model_name:
        console.print(f"\n[yellow]Already using model: {new_model}[/yellow]\n")
        return None

    # Return the new model name to signal a switch is needed
    return new_model


def handle_command(
    command: str, agent, token_tracker: TokenTracker, session_state: SessionState | None = None
) -> str | bool:
    """Handle slash commands.

    Returns:
        - "exit" to exit the CLI
        - "switch_model:<model_name>" to switch models
        - True if command was handled
        - False to pass to agent
    """
    cmd = command.lower().strip().lstrip("/")

    if cmd in ["quit", "exit", "q"]:
        return "exit"

    if cmd == "clear":
        # Reset agent conversation state
        agent.checkpointer = InMemorySaver()

        # Reset token tracking to baseline
        token_tracker.reset()

        # Clear screen and show fresh UI
        console.clear()
        console.print(DEEP_AGENTS_ASCII, style=f"bold {COLORS['primary']}")
        console.print()
        console.print(
            "... Fresh start! Screen cleared and conversation reset.", style=COLORS["agent"]
        )
        console.print()
        return True

    if cmd == "help":
        show_interactive_help()
        return True

    if cmd == "tokens":
        token_tracker.display_session()
        return True

    # Handle /model command
    if cmd == "model" or cmd.startswith("model "):
        if session_state is None:
            console.print("\n[red]Error: Session state not available[/red]\n")
            return True

        # Extract args after "model"
        args = cmd[5:].strip() if cmd.startswith("model ") else ""
        new_model = handle_model_command(args, session_state)

        if new_model:
            # Signal that model switch is requested
            return f"switch_model:{new_model}"
        return True

    console.print()
    console.print(f"[yellow]Unknown command: /{cmd}[/yellow]")
    console.print("[dim]Type /help for available commands.[/dim]")
    console.print()
    return True


def execute_bash_command(command: str) -> bool:
    """Execute a bash command and display output. Returns True if handled."""
    cmd = command.strip().lstrip("!")

    if not cmd:
        return True

    try:
        console.print()
        console.print(f"[dim]$ {cmd}[/dim]")

        # Execute the command
        result = subprocess.run(
            cmd, check=False, shell=True, capture_output=True, text=True, timeout=30, cwd=Path.cwd()
        )

        # Display output
        if result.stdout:
            console.print(result.stdout, style=COLORS["dim"], markup=False)
        if result.stderr:
            console.print(result.stderr, style="red", markup=False)

        # Show return code if non-zero
        if result.returncode != 0:
            console.print(f"[dim]Exit code: {result.returncode}[/dim]")

        console.print()
        return True

    except subprocess.TimeoutExpired:
        console.print("[red]Command timed out after 30 seconds[/red]")
        console.print()
        return True
    except Exception as e:
        console.print(f"[red]Error executing command: {e}[/red]")
        console.print()
        return True
