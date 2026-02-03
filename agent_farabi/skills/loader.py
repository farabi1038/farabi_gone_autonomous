"""Skill loader - discovers and loads skills from SKILL.md files (OpenClaw/Anthropic format)."""

import logging
import re
import yaml
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Skill:
    """Represents a loaded skill."""
    name: str
    description: str
    category: str = "general"
    version: str = "1.0.0"
    author: str = ""
    instructions: str = ""
    tools: list[dict] = field(default_factory=list)
    requires_bins: list[str] = field(default_factory=list)
    requires_env: list[str] = field(default_factory=list)
    requires_python: list[str] = field(default_factory=list)
    platforms: list[str] = field(default_factory=lambda: ["darwin", "linux", "win32"])
    path: Path | None = None
    enabled: bool = True
    
    def to_system_prompt(self) -> str:
        return f"""
## Skill: {self.name}
{self.description}

{self.instructions}
"""


class SkillLoader:
    """Loads skills from SKILL.md files following OpenClaw/Anthropic conventions."""
    
    def __init__(self, skills_dirs: list[Path]):
        self.skills_dirs = skills_dirs
        self._skills: dict[str, Skill] = {}
    
    def discover_skills(self) -> list[Skill]:
        """Discover all skills in configured directories."""
        skills = []
        for skills_dir in self.skills_dirs:
            if not skills_dir.exists():
                continue
            for skill_file in skills_dir.rglob("SKILL.md"):
                try:
                    skill = self._load_skill(skill_file)
                    if skill:
                        skills.append(skill)
                        self._skills[skill.name] = skill
                        logger.info(f"Loaded skill: {skill.name} ({skill.category})")
                except Exception as e:
                    logger.error(f"Error loading skill from {skill_file}: {e}")
        return skills
    
    def _load_skill(self, skill_file: Path) -> Skill | None:
        """Load a skill from a SKILL.md file."""
        content = skill_file.read_text(encoding="utf-8")
        metadata = {}
        instructions = content
        
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                try:
                    metadata = yaml.safe_load(parts[1]) or {}
                    instructions = parts[2].strip()
                except yaml.YAMLError as e:
                    logger.warning(f"Invalid YAML in {skill_file}: {e}")
        
        # Derive category from folder structure (e.g., skills/coding/code-assistant)
        category = self._derive_category(skill_file)
        name = metadata.get("name", skill_file.parent.name)
        
        return Skill(
            name=name,
            description=metadata.get("description", ""),
            category=metadata.get("category", category),
            version=metadata.get("version", "1.0.0"),
            author=metadata.get("author", ""),
            instructions=instructions,
            tools=self._parse_tools(instructions),
            requires_bins=metadata.get("requires", {}).get("bins", []),
            requires_env=metadata.get("requires", {}).get("env", []),
            requires_python=metadata.get("requires", {}).get("python", []),
            platforms=metadata.get("platforms", ["darwin", "linux", "win32"]),
            path=skill_file,
            enabled=metadata.get("enabled", True),
        )
    
    def _derive_category(self, skill_file: Path) -> str:
        """Derive category from folder structure."""
        parts = skill_file.parent.parts
        # Look for category folder (e.g., coding, research, productivity)
        for i, part in enumerate(parts):
            if part in ("coding", "research", "productivity", "integrations", "devops"):
                return part
        return "general"
    
    def _parse_tools(self, instructions: str) -> list[dict]:
        """Parse tool definitions from instructions."""
        tools = []
        tool_pattern = r"```(?:json|yaml)\s*\n(.*?)\n```"
        matches = re.findall(tool_pattern, instructions, re.DOTALL)
        for match in matches:
            try:
                try:
                    import json
                    tool_def = json.loads(match)
                except:
                    tool_def = yaml.safe_load(match)
                if isinstance(tool_def, dict) and "name" in tool_def:
                    tools.append(tool_def)
            except:
                pass
        return tools
    
    def get_skill(self, name: str) -> Skill | None:
        return self._skills.get(name)
    
    def get_enabled_skills(self) -> list[Skill]:
        return [s for s in self._skills.values() if s.enabled]
    
    def get_skills_by_category(self, category: str) -> list[Skill]:
        return [s for s in self._skills.values() if s.category == category]
