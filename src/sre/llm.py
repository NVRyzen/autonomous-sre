"""Thin wrapper around the Anthropic SDK for structured agent reasoning.

Agents ask for a Pydantic model back; we send its JSON schema via
`output_config.format` so the response is guaranteed to parse.
"""

from __future__ import annotations

import copy
from typing import Any, TypeVar

import anthropic
import structlog
from pydantic import BaseModel

from sre.config import get_settings

log = structlog.get_logger()
T = TypeVar("T", bound=BaseModel)

_client: anthropic.AsyncAnthropic | None = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=get_settings().anthropic_api_key or None)
    return _client


def _strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Structured outputs require additionalProperties=false and every property required."""
    schema = copy.deepcopy(schema)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            for key in ("default", "title"):
                node.pop(key, None)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(schema)
    return schema


class LLMRefusal(RuntimeError):
    pass


async def structured(system: str, prompt: str, output: type[T], max_tokens: int = 16000) -> T:
    """Ask Claude for a response matching `output`'s schema."""
    s = get_settings()
    response = await _get_client().beta.messages.create(
        model=s.sre_llm_model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        thinking={"type": "adaptive"},
        output_config={
            "effort": s.sre_llm_effort,
            "format": {"type": "json_schema", "schema": _strict_schema(output.model_json_schema())},
        },
        # Server-side fallback: if a safety classifier declines, the API retries on a
        # fallback model within the same call instead of returning an empty refusal.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise LLMRefusal(str(response.stop_details))
    if response.stop_reason == "max_tokens":
        raise RuntimeError("LLM output truncated (max_tokens)")
    text = next(b.text for b in response.content if b.type == "text")
    log.debug("llm.structured", model=s.sre_llm_model, usage=response.usage.model_dump())
    return output.model_validate_json(text)
