"""Skills system for Farabi - modular capability extensions following OpenClaw/Anthropic conventions."""

from .loader import SkillLoader, Skill
from .registry import SkillRegistry

__all__ = ["SkillLoader", "Skill", "SkillRegistry"]
