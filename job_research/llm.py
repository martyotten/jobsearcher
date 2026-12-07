"""
One small helper that every agent uses to talk to Claude.

Each "agent" in this project is just:  a system prompt (its job description)
+ the input data  ->  Claude  ->  a validated Pydantic object.

Keeping the API call in one place means model choice, retries and error
handling live here, and the agent files stay focused on their prompts.
"""

from __future__ import annotations

import os
from typing import TypeVar

import anthropic
from pydantic import BaseModel

# Claude Opus 5.5 is the current default model. Override with CLAUDE_MODEL.
DEFAULT_MODEL = "claude-opus-5-5"

T = TypeVar("T", bound=BaseModel)

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    """Create the client once. It finds credentials on its own: ANTHROPIC_API_KEY,
    or a profile saved by `ant auth login`."""
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # retries 429/5xx twice by default
    return _client


class AgentError(RuntimeError):
    """Raised when Claude can't produce a usable answer."""


def ask_claude(
    *,
    system: str,
    prompt: str,
    output: type[T],
    effort: str = "medium",
    max_tokens: int = 16000,
) -> T:
    """Send one request and return Claude's answer as an instance of `output`.

    effort: "low" | "medium" | "high" | "xhigh" | "max". Higher = more careful
            thinking and more tokens. Each agent picks what suits its job.
    """
    response = client().beta.messages.parse(
        model=os.environ.get("CLAUDE_MODEL", DEFAULT_MODEL),
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        # Structured outputs: Claude's reply is forced to match this schema.
        output_format=output,
        # Claude thinks before answering; effort controls how much.
        thinking={"type": "adaptive"},
        output_config={"effort": effort},
        # If a safety classifier declines the request, the API retries it on a
        # suitable fallback model inside the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    if response.stop_reason == "refusal":
        raise AgentError(f"Claude declined this request: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise AgentError("Claude's answer was cut off. Raise max_tokens or send fewer jobs per batch.")
    if response.parsed_output is None:
        raise AgentError("Claude's answer didn't match the expected format.")
    return response.parsed_output
