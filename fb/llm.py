"""Small wrapper around the Claude API (needs ANTHROPIC_API_KEY)."""
from __future__ import annotations

import json
import os
import re

from .settings import S


class LLMError(RuntimeError):
    pass


def ask(prompt: str, max_tokens: int = 8000, system: str | None = None) -> str:
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise LLMError("ANTHROPIC_API_KEY is not set (GitHub: Settings → Secrets → Actions).")
    import anthropic

    client = anthropic.Anthropic(api_key=key)
    kwargs = dict(model=S["claude_model"], max_tokens=max_tokens,
                  messages=[{"role": "user", "content": prompt}])
    if system:
        kwargs["system"] = system
    try:
        with client.messages.stream(**kwargs) as stream:   # streaming: no time-out on long scripts
            msg = stream.get_final_message()
    except Exception as e:
        text = str(e).lower()
        if "credit balance" in text or "billing" in text:
            raise LLMError("Claude credits empty - top up at console.anthropic.com -> Billing.") from e
        if "authentication" in text or "invalid x-api-key" in text or "401" in text:
            raise LLMError("Claude key not accepted - check the ANTHROPIC_API_KEY secret on GitHub.") from e
        raise
    text = "".join(getattr(b, "text", "") for b in msg.content)
    stop = getattr(msg, "stop_reason", "")
    if not text.strip():
        raise LLMError(f"Claude sent an empty reply (stop reason: {stop or 'unknown'}).")
    if stop == "max_tokens":
        raise LLMError(f"Claude's reply was cut off at {max_tokens} tokens.")
    return text


def json_from(text: str):
    """Pull the first JSON object/array out of a reply (tolerates ```json fences)."""
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise LLMError("No JSON in Claude's reply: " + " ".join(text[:300].split()))
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    end = text.rfind(closer)
    return json.loads(text[start:end + 1])


def ask_json(prompt: str, max_tokens: int = 8000, system: str | None = None):
    last = None
    for attempt in range(3):
        try:
            extra = "" if attempt == 0 else "\n\nIMPORTANT: reply with ONE valid JSON object only, no other text."
            tokens = max_tokens if attempt < 2 else int(max_tokens * 1.25)
            return json_from(ask(prompt + extra, tokens, system))
        except json.JSONDecodeError as e:
            last = e
        except LLMError as e:
            if "credits" in str(e) or "key" in str(e):
                raise
            last = e
    raise LLMError(f"Could not get valid JSON from Claude: {last}")
