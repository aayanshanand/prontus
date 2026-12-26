# ruff: noqa: E501
"""Planners reached over HTTP, using only the standard library so start-up stays fast."""

from __future__ import annotations

import base64
import http.client
import json
import os
import re
import socket
import urllib.error
import urllib.request
from collections.abc import Iterator

from prontus.planners.base import SCHEMA, SYSTEM, Ask, End, PlannerError, StepStream, render
from prontus.power import tight
from prontus.types import Step

_DESIGNS = re.compile(r"\b(?:draw|sketch|design|poster|logo|banner|layout|mock ?up|wireframe|diagram|flow ?chart|bana\w*)\b", re.I)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a local server must not be able to bounce screen text elsewhere
        return None


class _Http:
    name = "http"
    about = ""  # what is on this Mac; part of the fixed prompt, so it is only read once

    def __init__(self, model: str, base: str):
        self.model, self.base = model, base.rstrip("/")
        # No proxy for local servers: loopback traffic has to stay on this machine.
        local = any(h in self.base for h in ("://127.", "://localhost", "://[::1]"))
        handlers = [_NoRedirect()] + ([urllib.request.ProxyHandler({})] if local else [])
        self.patience = 90 if local else 20  # seconds without a word
        self._reading: set = set()  # answers that are coming in
        self._open = urllib.request.build_opener(*handlers).open

    def _headers(self) -> dict[str, str]:
        return {"content-type": "application/json"}

    def _lines(self, path: str, body: dict, timeout: float = 0) -> Iterator[str]:
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(), self._headers())  # noqa: S310
        try:
            with self._open(req, timeout=timeout or self.patience) as res:
                self._reading.add(res)
                try:
                    for raw in res:
                        if line := raw.decode("utf-8", "replace").strip():
                            yield line
                finally:
                    self._reading.discard(res)
        except urllib.error.HTTPError as e:
            detail = e.read(500).decode("utf-8", "replace")
            raise PlannerError(self._explain(e.code, detail)) from e
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, ValueError, AttributeError) as e:
            raise PlannerError(f"No answer from {self.base}. Is it running?") from e

    def _explain(self, code: int, detail: str) -> str:
        return f"{self.name} answered with error {code}: {detail[:200]}"

    def _deltas(self, ask: Ask) -> Iterator[str]:
        raise NotImplementedError

    def plan(self, ask: Ask) -> Iterator[Step | End]:
        stream = StepStream(ask)
        for text in self._deltas(ask):
            yield from stream.feed(text)
        yield stream.end()

    def cancel(self) -> None:
        """Hang up. Closing the socket wakes whoever is waiting for the next line."""
        for res in list(self._reading):
            try:
                sock = getattr(getattr(res.fp, "raw", None), "_sock", None)
                if sock is not None:
                    sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def warm(self) -> None: ...
    def close(self) -> None: ...


class Ollama(_Http):
    name = "Ollama"
    _blind: set[str] = {"qwen3.5:4b-mlx"}  # models that turned out not to take pictures

    @property
    def sees(self) -> bool:
        return self.model not in self._blind and not self.model.startswith(("lfm3:", "gpt-oss"))

    def _body(self, ask: Ask) -> dict:
        user: dict = {"role": "user", "content": render(ask, 60)}  # reading the prompt is the slow part on a laptop
        if ask.image:
            user["images"] = [base64.b64encode(ask.image).decode()]
        return {"model": self.model, "stream": True, "think": False, "keep_alive": "2m" if tight() else "30m", "format": SCHEMA,
                "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1800 if re.search(r"\b(?:draw|sketch|bana)", ask.request, re.I) else 900},
                "messages": [{"role": "system", "content": SYSTEM + self.about}, user]}

    def _deltas(self, ask: Ask) -> Iterator[str]:
        for line in self._lines("/api/chat", self._body(ask)):
            data = json.loads(line)
            if data.get("error"):
                raise PlannerError(f"Ollama: {data['error']}")
            yield (data.get("message") or {}).get("content") or ""

    def _explain(self, code: int, detail: str) -> str:
        if code == 404:
            return f"The model {self.model} is not downloaded yet. Run: ollama pull {self.model}"
        if "does not support" in detail and ("image" in detail or "input" in detail):
            self._blind.add(self.model)
            return "I would need to see this window, and the model on this Mac cannot look at pictures"
        return super()._explain(code, detail)

    def warm(self) -> None:
        """Load the model and cache the system prompt, so the first real request does not pay for either."""
        body = {"model": self.model, "stream": False, "think": False, "keep_alive": "2m" if tight() else "30m",
                "options": {"num_ctx": 8192, "num_predict": 1}, "messages": [{"role": "system", "content": SYSTEM + self.about}]}
        for _ in self._lines("/api/chat", body):
            pass


class OpenAICompatible(_Http):
    name = "The model server"
    _key: str | None = None
    _loose = False  # some servers cannot hold a model to a form as large as ours, so they are only told to answer in JSON

    @property
    def sees(self) -> bool:
        return "gpt-oss" not in self.model

    def _explain(self, code: int, detail: str) -> str:
        if code == 429:
            return "The free limit is used up for now. Wait a little, or switch back with: prontus use local"
        if code in {401, 403}:
            return "The key was refused. Set it again with: prontus use, and the service's name"
        return super()._explain(code, detail)

    def _headers(self) -> dict[str, str]:
        from prontus.models import read_key, service_for

        # A key only ever goes to the service it belongs to.
        service = service_for(self.base)
        if service and self._key is None:
            self._key = read_key(service.name)
            if not self._key:
                raise PlannerError(f"There is no key for {service.name} yet. In Terminal, run: prontus use {service.name}")
        key = self._key or (None if service else os.environ.get("PRONTUS_API_KEY"))
        return super()._headers() | ({"authorization": f"Bearer {key}"} if key else {})

    def _deltas(self, ask: Ask) -> Iterator[str]:
        self._loose = self._loose or "googleapis" in self.base
        try:
            yield from self._written(ask)
        except PlannerError as e:
            if self._loose or "error 400" not in str(e) or not re.search(r"schema|response_format|constraint", str(e), re.I):
                raise
            self._loose = True
            yield from self._written(ask)

    def _written(self, ask: Ask) -> Iterator[str]:
        content: object = render(ask, 150)
        if ask.image:
            url = "data:image/jpeg;base64," + base64.b64encode(ask.image).decode()
            content = [{"type": "text", "text": content}, {"type": "image_url", "image_url": {"url": url}}]
        form: dict = {"type": "json_object"}
        if not self._loose:
            form = {"type": "json_schema", "json_schema": {"name": "plan", "schema": SCHEMA}}
        body = {"model": self.model, "stream": True, "temperature": 0, "max_tokens": 9000 if _DESIGNS.search(ask.request) else 4000,
                "response_format": form,
                "messages": [{"role": "system", "content": SYSTEM + self.about}, {"role": "user", "content": content}]}
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"  # these think before they answer, and here speed matters more
        for line in self._lines("/chat/completions", body):
            if not line.startswith("data:") or line.endswith("[DONE]"):
                continue
            choices = json.loads(line[5:]).get("choices") or [{}]
            yield (choices[0].get("delta") or {}).get("content") or ""


class Anthropic(_Http):
    name = "The Claude API"
    sees = True

    def _headers(self) -> dict[str, str]:
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise PlannerError("Set ANTHROPIC_API_KEY to use the Claude API planner.")
        return super()._headers() | {"x-api-key": key, "anthropic-version": "2023-06-01"}

    def _deltas(self, ask: Ask) -> Iterator[str]:
        content: list[dict] = [{"type": "text", "text": render(ask)}]
        if ask.image:
            content.insert(0, image_block(ask.image))
        body = {"model": self.model, "max_tokens": 9000 if _DESIGNS.search(ask.request) else 4000, "stream": True,
                "system": [{"type": "text", "text": SYSTEM + self.about, "cache_control": {"type": "ephemeral"}}],
                "messages": [{"role": "user", "content": content}]}
        for line in self._lines("/v1/messages", body):
            if line.startswith("data:"):
                data = json.loads(line[5:])
                if data.get("type") == "error":
                    raise PlannerError(f"The Claude API: {data['error'].get('message', 'unknown error')}")
                yield (data.get("delta") or {}).get("text") or ""


def image_block(jpeg: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(jpeg).decode()}}
