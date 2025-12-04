"""
LLM plugin to integrate nix-ai-tools agents.

This plugin provides two integration methods:

1. Model mode: `llm -m nix-gemini "prompt"`
   - Integrates with llm's logging, templates, and model system
   - Simple prompt/response workflow

2. Agent mode: `llm -a gemini [args...]`
   - Full passthrough to the underlying agent
   - Access to all agent features (interactive modes, TUI, etc.)
"""

import llm
import subprocess
import sys
import os
from typing import Iterator, Optional

# This MUST match the URI used in the flake.nix input for consistency.
NIX_AI_TOOLS_FLAKE_URI = "github:numtide/nix-ai-tools/main"

# Agent definitions: agent_name -> (package_name, description)
AGENTS = {
    "claude": ("claude-code", "Anthropic's Claude Code agent"),
    "gemini": ("gemini-cli", "Google's Gemini CLI agent"),
    "opencode": ("opencode", "OpenCode agent"),
}


# =============================================================================
# Agent Mode: Early interception of -a flag for full passthrough
# =============================================================================


def run_agent(agent_name: str, args: list[str]) -> int:
    """Run a nix-ai-tools agent with the given arguments."""
    if agent_name not in AGENTS:
        print(f"Error: Unknown agent '{agent_name}'", file=sys.stderr)
        print(f"Available agents: {', '.join(AGENTS.keys())}", file=sys.stderr)
        return 1

    package_name, _ = AGENTS[agent_name]

    command = [
        "nix",
        "run",
        "--extra-experimental-features",
        "nix-command flakes",
        f"{NIX_AI_TOOLS_FLAKE_URI}#{package_name}",
        "--",
    ] + args

    try:
        result = subprocess.run(
            command,
            stdin=sys.stdin,
            stdout=sys.stdout,
            stderr=sys.stderr,
        )
        return result.returncode

    except FileNotFoundError:
        print(
            "Error: 'nix' command not found. Ensure Nix is installed and in PATH.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def print_agent_help():
    """Print help for the -a flag."""
    print("Usage: llm -a <agent> [agent_args...]")
    print("")
    print("Run a nix-ai-tools agent with full passthrough.")
    print("")
    print("Available agents:")
    for name, (_, desc) in AGENTS.items():
        print(f"  {name:12} - {desc}")
    print("")
    print("Examples:")
    print("  llm -a gemini --help          # Show gemini-cli help")
    print("  llm -a gemini 'Your prompt'   # Run gemini with a prompt")
    print("  llm -a claude --version       # Show claude version")
    print("")
    print("For model mode (llm integration), use: llm -m nix-<agent> 'prompt'")


def intercept_agent_flag():
    """
    Check for -a flag early and handle agent passthrough.
    This runs at module import time, before Click processes arguments.
    """
    args = sys.argv[1:]  # Skip the 'llm' command itself

    # Look for -a or --agent-cli flag
    if "-a" in args:
        idx = args.index("-a")
    elif "--agent-cli" in args:
        idx = args.index("--agent-cli")
    else:
        return  # No agent flag, let llm handle normally

    # Check if there's an agent name after -a
    if idx + 1 >= len(args):
        print_agent_help()
        sys.exit(0)

    agent_name = args[idx + 1]

    # Handle --help after -a (show our help)
    if agent_name in ("--help", "-h"):
        print_agent_help()
        sys.exit(0)

    # Handle --list
    if agent_name in ("--list", "-l"):
        print("Available nix-ai-tools agents:\n")
        for name, (_, desc) in AGENTS.items():
            print(f"  {name:12} - {desc}")
        sys.exit(0)

    # Get remaining args after agent name
    agent_args = args[idx + 2 :]

    # Run the agent and exit
    exit_code = run_agent(agent_name, agent_args)
    sys.exit(exit_code)


# Run interception at module load time
# Only intercept if we're being run as the llm CLI (not imported for other purposes)
if os.path.basename(sys.argv[0]) in ("llm", ".llm-wrapped"):
    intercept_agent_flag()


# =============================================================================
# Model Mode: LLM model wrappers via `llm -m nix-<agent>`
# =============================================================================


class NixAgentModel(llm.Model):
    """
    LLM model wrapper for nix-ai-tools agents.

    This allows using agents with the standard llm interface:
        llm -m gemini "Your prompt"

    Note: This is for simple prompt/response workflows only.
    For full agent features, use: llm -a gemini
    """

    can_stream = True

    def __init__(self, model_id: str, package_name: str, description: str):
        self.model_id = model_id
        self._package_name = package_name
        self._description = description

    def __str__(self):
        return f"NixAgent: {self.model_id}"

    def execute(
        self,
        prompt: llm.Prompt,
        stream: bool,
        response: llm.Response,
        conversation: Optional[llm.Conversation] = None,
    ) -> Iterator[str]:
        """Execute a prompt against the nix-ai-tools agent."""

        # Build the prompt text
        prompt_text = prompt.prompt or ""

        # Handle system prompt if provided
        system_prompt = prompt.system or ""

        # Combine system and user prompt
        full_prompt = prompt_text
        if system_prompt:
            full_prompt = f"{system_prompt}\n\n{prompt_text}"

        # Build the command based on the agent type
        command = [
            "nix",
            "run",
            "--extra-experimental-features",
            "nix-command flakes",
            f"{NIX_AI_TOOLS_FLAKE_URI}#{self._package_name}",
            "--",
        ]

        # Agent-specific argument handling for non-interactive mode
        if self._package_name == "gemini-cli":
            # gemini-cli: positional prompt for one-shot mode
            command.extend([full_prompt])

        elif self._package_name == "claude-code":
            # claude-code: --print -p for non-interactive output
            command.extend(["--print", "--prompt", full_prompt])

        elif self._package_name == "opencode":
            # opencode: positional prompt
            command.extend([full_prompt])

        else:
            # Generic fallback
            command.extend([full_prompt])

        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Stream output line by line
            if process.stdout:
                for line in iter(process.stdout.readline, ""):
                    yield line

            # Wait for completion and check for errors
            _, stderr = process.communicate()

            if process.returncode != 0 and stderr:
                yield f"\n[Agent Error (exit {process.returncode})]: {stderr}"

        except FileNotFoundError:
            yield "[Error: 'nix' command not found. Ensure Nix is installed and in PATH.]"
        except Exception as e:
            yield f"[Error: {e}]"


@llm.hookimpl
def register_models(register):
    """Register nix-ai-tools agents as LLM models."""
    for agent_name, (package_name, description) in AGENTS.items():
        register(
            NixAgentModel(agent_name, package_name, description),
        )
