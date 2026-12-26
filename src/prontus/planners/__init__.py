from __future__ import annotations

from dataclasses import replace

from prontus.config import Config
from prontus.planners.base import Planner


def make(cfg: Config) -> Planner | None:
    """The owner's main model, and with it the stronger one they allowed for hard requests, if any."""
    main = _one(cfg)
    if main is None or cfg.offline:
        return main
    names = [n for n in cfg.fast.replace(" ", "").split(",") if n and n != cfg.helper]
    if (not cfg.helper or cfg.helper == cfg.planner) and not names:
        return main
    from prontus.planners.auto import Auto

    fast = [_named(helper_config(replace(cfg, helper=n)), n) for n in names]
    strong = _helper(cfg) if cfg.helper and cfg.helper != cfg.planner else fast.pop(0)
    if cfg.helper != "claude-code" and cfg.planner != "claude-code" and cfg.backup == "claude-code":
        from prontus.planners.claude_code import ClaudeCode, _find

        if _find():  # their own plan stands behind the free services, which run out and stall
            fast.append(ClaudeCode())
    return Auto(main, strong, fast=fast)


def _helper(cfg: Config) -> Planner:
    from prontus.models import SERVICES

    return _named(helper_config(cfg), cfg.helper) if cfg.helper in SERVICES else _one(helper_config(cfg))


def _named(cfg: Config, name: str) -> Planner:
    planner = _one(cfg)
    planner.name = name.capitalize()
    return planner


def helper_config(cfg: Config) -> Config:
    from prontus.models import SERVICES

    if x := SERVICES.get(cfg.helper):
        return replace(cfg, planner="openai", model=x.model, base_url=x.base, helper="", offline=False)
    return replace(cfg, planner=cfg.helper, model="", base_url="", helper="", offline=False)


def _one(cfg: Config) -> Planner | None:
    cfg.check()
    if cfg.planner == "none":
        return None
    if cfg.planner == "claude-code":
        from prontus.planners.claude_code import ClaudeCode

        return ClaudeCode(cfg.model_name)
    if cfg.planner == "anthropic":
        from prontus.planners.http import Anthropic

        return Anthropic(cfg.model_name, cfg.base_url or "https://api.anthropic.com")
    if cfg.planner == "openai":
        from prontus.planners.http import OpenAICompatible

        return OpenAICompatible(cfg.model_name, cfg.endpoint)
    from prontus.planners.http import Ollama

    return Ollama(cfg.model_name, cfg.endpoint)
