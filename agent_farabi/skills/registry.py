"""Skill registry - manages skill discovery, loading, and execution."""

import logging
import platform
import shutil
import os
from pathlib import Path
from typing import Any, Callable

from .loader import SkillLoader, Skill

logger = logging.getLogger(__name__)


class SkillRegistry:
    """Central registry for managing skills (OpenClaw-style)."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        
        # Skill directories (priority: workspace > user > bundled)
        # Following OpenClaw convention: workspace skills override user skills override bundled
        self.skills_dirs = [
            workspace_dir / "skills",                    # Workspace-specific skills
            Path.home() / ".farabi" / "skills",          # User skills
            Path(__file__).parent / "bundled",           # Bundled skills
        ]
        
        self.loader = SkillLoader(self.skills_dirs)
        self._skills: dict[str, Skill] = {}
        self._tool_handlers: dict[str, Callable] = {}
    
    def initialize(self) -> None:
        """Initialize the skill registry."""
        for skills_dir in self.skills_dirs[:2]:
            skills_dir.mkdir(parents=True, exist_ok=True)
        self.reload_skills()
    
    def reload_skills(self) -> None:
        """Reload all skills from disk."""
        self._skills.clear()
        skills = self.loader.discover_skills()
        current_platform = platform.system().lower()
        if current_platform == "windows":
            current_platform = "win32"
        
        for skill in skills:
            if current_platform not in skill.platforms:
                logger.debug(f"Skipping skill {skill.name}: not compatible with {current_platform}")
                continue
            if not self._check_bins(skill.requires_bins):
                logger.warning(f"Skill {skill.name} missing binaries: {skill.requires_bins}")
                skill.enabled = False
            missing_env = [e for e in skill.requires_env if not os.environ.get(e)]
            if missing_env:
                logger.warning(f"Skill {skill.name} missing env vars: {missing_env}")
                skill.enabled = False
            self._skills[skill.name] = skill
        
        logger.info(f"Loaded {len(self._skills)} skills ({len(self.get_enabled_skills())} enabled)")
    
    def _check_bins(self, bins: list[str]) -> bool:
        for bin_name in bins:
            if not shutil.which(bin_name):
                return False
        return True
    
    def get_skill(self, name: str) -> Skill | None:
        return self._skills.get(name)
    
    def get_enabled_skills(self) -> list[Skill]:
        return [s for s in self._skills.values() if s.enabled]
    
    def get_skills_by_category(self, category: str) -> list[Skill]:
        return [s for s in self._skills.values() if s.category == category]
    
    def list_skills(self) -> list[dict]:
        return [
            {"name": s.name, "description": s.description, "category": s.category,
             "enabled": s.enabled, "version": s.version}
            for s in self._skills.values()
        ]
    
    def enable_skill(self, name: str) -> bool:
        skill = self._skills.get(name)
        if skill:
            skill.enabled = True
            return True
        return False
    
    def disable_skill(self, name: str) -> bool:
        skill = self._skills.get(name)
        if skill:
            skill.enabled = False
            return True
        return False
    
    def get_system_prompt_additions(self) -> str:
        """Get system prompt additions from all enabled skills."""
        additions = []
        for skill in self.get_enabled_skills():
            additions.append(skill.to_system_prompt())
        if additions:
            return "\n\n# Available Skills\n" + "\n".join(additions)
        return ""
    
    def get_all_tools(self) -> list[dict]:
        tools = []
        for skill in self.get_enabled_skills():
            tools.extend(skill.tools)
        return tools
    
    def register_tool_handler(self, tool_name: str, handler: Callable) -> None:
        self._tool_handlers[tool_name] = handler
    
    def execute_tool(self, tool_name: str, **kwargs) -> Any:
        handler = self._tool_handlers.get(tool_name)
        if handler:
            return handler(**kwargs)
        return f"No handler registered for tool: {tool_name}"
    
    def install_skill(self, skill_path: Path, target: str = "user") -> bool:
        target_dir = self.skills_dirs[1] if target == "user" else self.skills_dirs[0]
        skill_name = skill_path.name
        dest = target_dir / skill_name
        if dest.exists():
            logger.warning(f"Skill {skill_name} already exists at {dest}")
            return False
        import shutil
        shutil.copytree(skill_path, dest)
        self.reload_skills()
        return True
    
    def uninstall_skill(self, name: str) -> bool:
        skill = self._skills.get(name)
        if not skill or not skill.path:
            return False
        skill_dir = skill.path.parent
        if not any(str(skill_dir).startswith(str(d)) for d in self.skills_dirs[:2]):
            logger.error(f"Cannot uninstall bundled skill: {name}")
            return False
        import shutil
        shutil.rmtree(skill_dir)
        del self._skills[name]
        return True
