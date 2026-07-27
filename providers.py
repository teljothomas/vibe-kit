"""Provider-neutral LLM adapters used by the AI-OS execution engine.

The local provider is intentionally useful: it lets the platform be run and
tested without sharing project information with a model provider.  Supplying
the three AI_OS_LLM_* environment variables switches to an OpenAI-compatible
Chat Completions endpoint (including self-hosted compatible gateways).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


class LLMProvider(Protocol):
    name: str

    def complete(self, system: str, task: str) -> str:
        """Return a concise, reviewable phase artifact."""


@dataclass
class LocalPlanningProvider:
    """Deterministic provider for local development and offline demonstrations."""

    name: str = "local-planning"

    def complete(self, system: str, task: str) -> str:
        return (
            "## Governed execution draft\n\n"
            "This is a deterministic local planning artifact. It records what an "
            "assigned AI agent must prove before the human gate can accept the phase.\n\n"
            f"**Task**: {task}\n\n"
            "### Evidence required\n"
            "- Traceability from the stated requirement to a concrete deliverable\n"
            "- Explicit contract, dependency, and risk updates\n"
            "- Review notes from the required specialist roles\n"
            "- Test or validation evidence appropriate to this phase\n\n"
            "### Proposed next action\n"
            "Create the listed deliverables, attach evidence, request review, then "
            "let a human accept or reject the completion gate."
        )


@dataclass
class OpenAICompatibleProvider:
    """Minimal adapter for an OpenAI-compatible Chat Completions gateway."""

    base_url: str
    api_key: str
    model: str
    name: str = "openai-compatible"

    def complete(self, system: str, task: str) -> str:
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(
                {
                    "model": self.model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": task},
                    ],
                }
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"The configured model provider could not be reached: {exc}") from exc

        try:
            return payload["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("The model provider returned an unsupported response.") from exc


def configured_provider() -> LLMProvider:
    """Select a real provider only when configuration is complete."""

    base_url = os.getenv("AI_OS_LLM_BASE_URL")
    api_key = os.getenv("AI_OS_LLM_API_KEY")
    model = os.getenv("AI_OS_LLM_MODEL")
    if base_url and api_key and model:
        return OpenAICompatibleProvider(base_url, api_key, model)
    return LocalPlanningProvider()
