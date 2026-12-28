"""User-selected cloud replies. Requests never include OCR history or files."""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

from prontus.backends.base import ActionFailed


class Unavailable(ActionFailed):
    """Provider is rate limited or out of credits. Never redirect a prompt silently."""


def limit_error(provider, exc):
    try:
        error = json.load(exc)["error"]
        reasons = {error.get("code"), error.get("type")}
    except (ValueError, KeyError, AttributeError, TypeError, OSError):
        reasons = set()
    if reasons & {"credit_balance_exhausted", "insufficient_quota", "billing_hard_limit_reached"}:
        return Unavailable(f"{provider} API credits or quota exhausted. Check API billing or use a funded key in Settings.")
    delay = exc.headers.get("Retry-After", "") if exc.headers else ""
    hint = f"in {delay} seconds" if delay.isdigit() else "later"
    return Unavailable(f"{provider} rate limit reached. Retry {hint}.")


def answer(provider, key, question, jpeg=None):
    if not key:
        raise ActionFailed(f"Add a {provider} key in AI providers.")
    if provider == "OpenAI":
        url = "https://api.openai.com/v1/responses"
        headers = {"Authorization": "Bearer " + key}
        parts = [{"type": "input_text", "text": question}]
        if jpeg:
            data = base64.b64encode(jpeg).decode("ascii")
            parts.append({"type": "input_image", "image_url": "data:image/jpeg;base64," + data})
        payload = {"model": "gpt-4.1-mini", "store": False, "max_output_tokens": 1200,
                   "input": [{"role": "user", "content": parts}]}
    elif provider == "Gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        headers = {"x-goog-api-key": key}
        parts = [{"text": question}]
        if jpeg:
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(jpeg).decode("ascii")}})
        payload = {"contents": [{"parts": parts}]}
    else:
        raise ActionFailed("Select a provider first")
    request = urllib.request.Request(url, json.dumps(payload).encode(), headers | {"Content-Type": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=40) as response:  # noqa: S310
            data = json.load(response)
        if provider == "OpenAI":
            text = "\n".join(item["text"] for message in data["output"] for item in message.get("content", [])
                             if item.get("type") == "output_text")
        else:
            text = "\n".join(item["text"] for item in data["candidates"][0]["content"]["parts"] if "text" in item)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise limit_error(provider, exc) from None
        raise ActionFailed(f"{provider} returned HTTP {exc.code}. Check the API key, model access and quota.") from None
    except (ValueError, KeyError, IndexError, OSError):
        raise ActionFailed(f"{provider} did not return a usable reply. Check your connection.") from None
    if not text.strip():
        raise ActionFailed("No text was returned.")
    return text.strip()
