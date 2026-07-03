"""Isolated Groq access (SUPER PROMPT §2).

ALL Groq calls live in this module. Model is fixed to openai/gpt-oss-120b via
config. Provides:
  - chat()          : plain (optionally streaming) completion
  - chat_json()     : completion constrained to a JSON object, parsed + validated
  - web_search()    : Groq browser/web-search tool (Retrieval Agent only)

Real services only: these functions require GROQ_API_KEY.
"""
from __future__ import annotations

import json
import threading
from typing import Any, Iterator, TypeVar

from pydantic import BaseModel, ValidationError

from .config import get_settings

T = TypeVar("T", bound=BaseModel)

_client_lock = threading.Lock()
_client: Any = None


def _get_client() -> Any:
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.groq_configured:
            raise RuntimeError(
                "Groq is not configured. Set GROQ_API_KEY (see .env.example)."
            )
        with _client_lock:
            if _client is None:
                from groq import Groq

                _client = Groq(api_key=settings.groq_api_key)
    return _client


def _messages(system: str, user: str, history: list[dict] | None = None) -> list[dict]:
    msgs: list[dict] = [{"role": "system", "content": system}]
    if history:
        msgs.extend(history)
    msgs.append({"role": "user", "content": user})
    return msgs


# Reasoning-effort tiers (token optimization). Callers pass a tier name; the
# concrete effort level is resolved from config so it stays tunable per-deploy
# without touching agent code. Safety-critical agents use "critical"; simple/
# non-critical agents use "minimal" or "standard".
def resolve_effort(tier: str) -> str:
    """Map a tier name ('minimal'|'standard'|'critical') to a Groq effort level.

    Unknown values are treated as an explicit effort level and passed through,
    so existing call sites that pass 'low'/'medium'/'high' keep working.
    """
    s = get_settings()
    return {
        "minimal": s.reasoning_effort_minimal,
        "standard": s.reasoning_effort_standard,
        "critical": s.reasoning_effort_critical,
    }.get(tier, tier)


# gpt-oss-120b is a REASONING model: it spends tokens on an internal `reasoning`
# field before emitting `content`, and those tokens count against max_tokens.
# We therefore (a) keep generous token budgets and (b) use a low reasoning
# effort for structured/short calls so reasoning never starves the output.
def _extract_content(resp) -> tuple[str, str]:
    """Return (content, finish_reason). Empty content on a `length` finish means
    the token budget was exhausted (often by reasoning) before any content."""
    choice = resp.choices[0]
    content = choice.message.content or ""
    return content, (choice.finish_reason or "")


def chat(
    system: str,
    user: str,
    *,
    history: list[dict] | None = None,
    temperature: float = 0.3,
    max_tokens: int = 3000,
    reasoning_effort: str = "low",
) -> str:
    """Single-shot completion returning text."""
    settings = get_settings()
    effort = resolve_effort(reasoning_effort)
    resp = _get_client().chat.completions.create(
        model=settings.groq_model,
        messages=_messages(system, user, history),
        temperature=temperature,
        max_tokens=max_tokens,
        extra_body={"reasoning_effort": effort},
    )
    content, finish = _extract_content(resp)
    # A `length` finish means the budget was exhausted, whether or not any
    # content was emitted. Either case truncates the answer mid-thought, so
    # retry once with more headroom + minimal reasoning to free up output room.
    if finish == "length":
        resp = _get_client().chat.completions.create(
            model=settings.groq_model,
            messages=_messages(system, user, history),
            temperature=temperature,
            max_tokens=max_tokens * 2,
            extra_body={"reasoning_effort": "low"},
        )
        retry_content, retry_finish = _extract_content(resp)
        # Keep whichever is more complete: a fully-finished retry wins; otherwise
        # prefer the longer of the two so we never return less than we had.
        if retry_content and (retry_finish != "length" or len(retry_content) >= len(content)):
            content = retry_content
    return content


def stream_chat(
    system: str,
    user: str,
    *,
    history: list[dict] | None = None,
    temperature: float = 0.3,
    max_tokens: int = 3000,
    reasoning_effort: str = "low",
) -> Iterator[str]:
    """Streaming completion yielding text chunks."""
    settings = get_settings()
    effort = resolve_effort(reasoning_effort)
    stream = _get_client().chat.completions.create(
        model=settings.groq_model,
        messages=_messages(system, user, history),
        temperature=temperature,
        max_tokens=max_tokens,
        extra_body={"reasoning_effort": effort},
        stream=True,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def chat_json(
    system: str,
    user: str,
    schema: type[T],
    *,
    history: list[dict] | None = None,
    temperature: float = 0.0,
    max_tokens: int = 3000,
    reasoning_effort: str = "low",
) -> T:
    """Completion constrained to a JSON object, parsed into `schema`.

    Uses Groq's JSON response format (verified working for openai/gpt-oss-120b).
    The caller's system prompt must describe the exact JSON shape. Raises
    ValueError if the model returns invalid JSON or it fails schema validation.

    gpt-oss-120b is a reasoning model; reasoning_effort="low" + generous
    max_tokens keep reasoning from starving the JSON output.
    """
    settings = get_settings()
    effort = resolve_effort(reasoning_effort)

    def _call(mt: int):
        return _get_client().chat.completions.create(
            model=settings.groq_model,
            messages=_messages(system, user, history),
            temperature=temperature,
            max_tokens=mt,
            extra_body={"reasoning_effort": effort},
            response_format={"type": "json_object"},
        )

    resp = _call(max_tokens)
    raw, finish = _extract_content(resp)
    if not raw and finish == "length":
        resp = _call(max_tokens * 2)
        raw, _ = _extract_content(resp)
    raw = raw or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Groq did not return valid JSON: {e}\n---\n{raw[:500]}")
    try:
        return schema.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"Groq JSON failed schema validation: {e}\n---\n{raw[:500]}")


def web_search(query: str) -> list[dict]:
    """Groq browser/web-search tool. Retrieval Agent ONLY.

    Used strictly to check for newer law or verify a live contact; results are
    always flagged 'verify' by the caller (SUPER PROMPT §3.3, §10). Never used
    to generate legal conclusions.

    Returns a list of {title, snippet, url} dicts.
    """
    settings = get_settings()
    # TODO: Verify the exact Groq web-search / browser tool API.
    # Groq exposes server-side browsing/search tools whose names and request
    # shape change; confirm against current Groq docs before relying on this.
    # The block below is the tool-calling pattern; adjust the tool spec to the
    # currently documented Groq browser/search tool.
    try:
        resp = _get_client().chat.completions.create(
            model=settings.groq_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a search assistant. Use the web search tool to "
                        "find official, current Sri Lankan sources for the query. "
                        "Return only factual results; do not draw legal conclusions."
                    ),
                },
                {"role": "user", "content": query},
            ],
            temperature=0.0,
            # TODO: replace with the documented Groq web-search/browser tool spec.
            tools=[{"type": "browser_search"}],
            tool_choice="auto",
        )
        # TODO: parse Groq's tool/search result payload into {title,snippet,url}.
        # Shape varies by Groq API version; left minimal + flagged for review.
        content = resp.choices[0].message.content or ""
        return [{"title": "web result", "snippet": content, "url": None}]
    except Exception as e:  # noqa: BLE001 - web search is best-effort, never fatal
        return [{"title": "web_search unavailable", "snippet": str(e), "url": None}]
