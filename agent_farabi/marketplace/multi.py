"""Multi-marketplace support - ClawHub and Farabi marketplace."""

import asyncio
import json
import logging
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


@dataclass
class UnifiedSkill:
    """Unified skill representation across marketplaces."""
    id: str
    name: str
    description: str
    version: str
    author: str
    source: str  # "clawhub", "farabi"
    category: str = "general"
    tags: list[str] = field(default_factory=list)
    downloads: int = 0
    rating: float = 0.0
    url: str = ""
    install_url: str = ""
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "author": self.author,
            "source": self.source,
            "category": self.category,
            "tags": self.tags,
            "downloads": self.downloads,
            "rating": self.rating,
            "url": self.url,
        }


class ClawHubClient:
    """Client for ClawHub (OpenClaw skills)."""
    
    BASE_URL = "https://clawhub.ai"
    API_URL = "https://api.clawhub.ai"
    
    def __init__(self):
        self._cache: dict[str, UnifiedSkill] = {}
    
    async def search(self, query: str = None, category: str = None,
                     limit: int = 20) -> list[UnifiedSkill]:
        """Search ClawHub for skills."""
        try:
            import aiohttp
            
            params = {"limit": limit}
            if query:
                params["q"] = query
            if category:
                params["category"] = category
            
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.API_URL}/skills/search",
                    params=params
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [self._parse_skill(s) for s in data.get("skills", [])]
                    
                    # Fallback: try GitHub awesome-openclaw-skills
                    return await self._search_github(session, query, limit)
                    
        except ImportError:
            logger.error("aiohttp not installed")
        except Exception as e:
            logger.error(f"ClawHub search failed: {e}")
        
        return []
    
    async def _search_github(self, session, query: str, limit: int) -> list[UnifiedSkill]:
        """Search GitHub for OpenClaw skills."""
        try:
            async with session.get(
                "https://api.github.com/repos/VoltAgent/awesome-openclaw-skills/contents/skills"
            ) as resp:
                if resp.status != 200:
                    return []
                items = await resp.json()
            
            skills = []
            for item in items[:limit]:
                if item["type"] == "dir":
                    skill = await self._fetch_github_skill(session, item["name"], item["path"])
                    if skill:
                        if not query or query.lower() in skill.name.lower():
                            skills.append(skill)
            
            return skills
            
        except Exception as e:
            logger.debug(f"GitHub search failed: {e}")
            return []
    
    async def _fetch_github_skill(self, session, name: str, path: str) -> UnifiedSkill | None:
        """Fetch a skill from GitHub."""
        try:
            async with session.get(
                f"https://api.github.com/repos/VoltAgent/awesome-openclaw-skills/contents/{path}/SKILL.md"
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                download_url = data.get("download_url", "")
            
            async with session.get(download_url) as resp:
                if resp.status != 200:
                    return None
                content = await resp.text()
            
            return self._parse_skill_md(name, content, download_url)
            
        except Exception:
            return None
    
    def _parse_skill_md(self, name: str, content: str, url: str) -> UnifiedSkill:
        """Parse a SKILL.md file."""
        try:
            # Extract YAML frontmatter
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    frontmatter = yaml.safe_load(parts[1])
                    return UnifiedSkill(
                        id=f"clawhub_{name}",
                        name=frontmatter.get("name", name),
                        description=frontmatter.get("description", ""),
                        version=frontmatter.get("version", "1.0.0"),
                        author=frontmatter.get("author", "unknown"),
                        source="clawhub",
                        category=frontmatter.get("category", "general"),
                        tags=frontmatter.get("tags", []),
                        url=url,
                        install_url=url,
                    )
        except Exception:
            pass
        
        return UnifiedSkill(
            id=f"clawhub_{name}",
            name=name,
            description="OpenClaw skill",
            version="1.0.0",
            author="unknown",
            source="clawhub",
            url=url,
            install_url=url,
        )
    
    def _parse_skill(self, data: dict) -> UnifiedSkill:
        """Parse skill from API response."""
        return UnifiedSkill(
            id=f"clawhub_{data.get('id', data.get('name', ''))}",
            name=data.get("name", ""),
            description=data.get("description", ""),
            version=data.get("version", "1.0.0"),
            author=data.get("author", "unknown"),
            source="clawhub",
            category=data.get("category", "general"),
            tags=data.get("tags", []),
            downloads=data.get("downloads", 0),
            rating=data.get("rating", 0.0),
            url=data.get("url", ""),
            install_url=data.get("download_url", ""),
        )
    
    async def install(self, skill: UnifiedSkill, target_dir: Path) -> bool:
        """Install a ClawHub skill."""
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                async with session.get(skill.install_url) as resp:
                    if resp.status != 200:
                        return False
                    content = await resp.text()
            
            # Save directly as SKILL.md
            skill_dir = target_dir / skill.category / skill.name
            skill_dir.mkdir(parents=True, exist_ok=True)
            (skill_dir / "SKILL.md").write_text(content)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to install ClawHub skill: {e}")
            return False


class MultiMarketplace:
    """Unified interface for skill marketplaces."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.skills_dir = workspace_dir / "skills"
        self.installed_file = workspace_dir / "marketplace" / "installed.json"
        self.installed_file.parent.mkdir(parents=True, exist_ok=True)
        
        self._clawhub = ClawHubClient()
        self._installed: dict[str, dict] = {}
        
        self._load_installed()
    
    def _load_installed(self) -> None:
        """Load installed skills registry."""
        if self.installed_file.exists():
            try:
                self._installed = json.loads(self.installed_file.read_text())
            except Exception:
                pass
    
    def _save_installed(self) -> None:
        """Save installed skills registry."""
        self.installed_file.write_text(json.dumps(self._installed, indent=2))
    
    async def search(self, query: str = None, source: str = None,
                     category: str = None, limit: int = 20) -> list[UnifiedSkill]:
        """Search marketplaces."""
        results = []
        
        # Search ClawHub
        if source in (None, "clawhub"):
            try:
                clawhub_results = await self._clawhub.search(query, category, limit)
                results.extend(clawhub_results)
            except Exception as e:
                logger.error(f"ClawHub search failed: {e}")
        
        # Sort by downloads/rating
        results.sort(key=lambda s: (s.downloads, s.rating), reverse=True)
        
        return results[:limit]
    
    async def install(self, skill_id: str, source: str = None) -> dict:
        """Install a skill from marketplace."""
        # Determine source from ID prefix
        if skill_id.startswith("clawhub_"):
            source = "clawhub"
            skill_id = skill_id[8:]
        
        # Search for the skill
        results = await self.search(skill_id, source=source, limit=10)
        skill = next((s for s in results if skill_id in s.id or skill_id == s.name), None)
        
        if not skill:
            return {"success": False, "error": f"Skill not found: {skill_id}"}
        
        # Install
        success = False
        if skill.source == "clawhub":
            success = await self._clawhub.install(skill, self.skills_dir)
        
        if success:
            self._installed[skill.id] = {
                "name": skill.name,
                "version": skill.version,
                "source": skill.source,
                "installed_at": datetime.utcnow().isoformat(),
            }
            self._save_installed()
            return {"success": True, "name": skill.name, "version": skill.version}
        
        return {"success": False, "error": "Installation failed"}
    
    def uninstall(self, skill_id: str) -> bool:
        """Uninstall a skill."""
        if skill_id not in self._installed:
            return False
        
        info = self._installed[skill_id]
        
        # Find and remove skill directory
        for category_dir in self.skills_dir.iterdir():
            if category_dir.is_dir():
                skill_dir = category_dir / info["name"]
                if skill_dir.exists():
                    shutil.rmtree(skill_dir)
                    break
        
        del self._installed[skill_id]
        self._save_installed()
        return True
    
    def list_installed(self) -> list[dict]:
        """List all installed marketplace skills."""
        return [{"id": k, **v} for k, v in self._installed.items()]
    
    async def update_all(self) -> list[dict]:
        """Update all installed skills."""
        results = []
        
        for skill_id, info in list(self._installed.items()):
            # Search for latest version
            search_results = await self.search(info["name"], source=info["source"], limit=5)
            skill = next((s for s in search_results if s.name == info["name"]), None)
            
            if skill and skill.version != info.get("version"):
                # Reinstall
                self.uninstall(skill_id)
                result = await self.install(skill.id)
                results.append({
                    "name": info["name"],
                    "updated": result.get("success", False),
                    "old_version": info.get("version"),
                    "new_version": skill.version,
                })
            else:
                results.append({
                    "name": info["name"],
                    "updated": False,
                    "reason": "Already up to date",
                })
        
        return results
    
    def get_sources(self) -> list[dict]:
        """Get available marketplace sources."""
        return [
            {
                "id": "clawhub",
                "name": "ClawHub",
                "description": "OpenClaw skills marketplace",
                "url": "https://clawhub.ai",
            },
            {
                "id": "farabi",
                "name": "Agent Farabi Marketplace",
                "description": "Official Farabi skills",
                "url": "https://marketplace.farabi.dev",
            },
        ]
