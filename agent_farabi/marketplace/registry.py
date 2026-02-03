"""Skills marketplace registry for discovering and installing skills."""

import json
import logging
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Default marketplace URL (could be self-hosted)
DEFAULT_MARKETPLACE_URL = "https://marketplace.farabi.dev"


@dataclass
class MarketplaceSkill:
    """A skill available in the marketplace."""
    id: str
    name: str
    description: str
    category: str
    version: str
    author: str
    downloads: int = 0
    rating: float = 0.0
    tags: list[str] = field(default_factory=list)
    url: str = ""
    created_at: str = ""
    updated_at: str = ""
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "version": self.version,
            "author": self.author,
            "downloads": self.downloads,
            "rating": self.rating,
            "tags": self.tags,
            "url": self.url,
        }


class SkillsMarketplace:
    """Client for the Farabi skills marketplace."""
    
    def __init__(self, workspace_dir: Path, marketplace_url: str = None):
        self.workspace_dir = workspace_dir
        self.marketplace_url = marketplace_url or DEFAULT_MARKETPLACE_URL
        self.cache_dir = workspace_dir / "marketplace" / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.installed_file = workspace_dir / "marketplace" / "installed.json"
        self._cache: dict[str, MarketplaceSkill] = {}
        self._installed: dict[str, dict] = {}
        self._load_installed()
    
    def _load_installed(self) -> None:
        """Load installed skills registry."""
        if self.installed_file.exists():
            try:
                self._installed = json.loads(self.installed_file.read_text())
            except Exception as e:
                logger.error(f"Failed to load installed skills: {e}")
    
    def _save_installed(self) -> None:
        """Save installed skills registry."""
        self.installed_file.parent.mkdir(parents=True, exist_ok=True)
        self.installed_file.write_text(json.dumps(self._installed, indent=2))
    
    async def search(self, query: str = None, category: str = None,
                     tags: list[str] = None, limit: int = 20) -> list[MarketplaceSkill]:
        """Search the marketplace for skills."""
        try:
            import aiohttp
            
            params = {"limit": limit}
            if query:
                params["q"] = query
            if category:
                params["category"] = category
            if tags:
                params["tags"] = ",".join(tags)
            
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.marketplace_url}/api/skills/search",
                    params=params,
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return [MarketplaceSkill(**s) for s in data.get("skills", [])]
                    else:
                        logger.error(f"Marketplace search failed: {resp.status}")
                        return []
                        
        except ImportError:
            logger.error("aiohttp not installed")
            return self._search_local(query, category)
        except Exception as e:
            logger.error(f"Marketplace search failed: {e}")
            return self._search_local(query, category)
    
    def _search_local(self, query: str = None, category: str = None) -> list[MarketplaceSkill]:
        """Search local cache when marketplace is unavailable."""
        results = []
        cache_file = self.cache_dir / "skills_index.json"
        
        if cache_file.exists():
            try:
                data = json.loads(cache_file.read_text())
                for skill_data in data.get("skills", []):
                    skill = MarketplaceSkill(**skill_data)
                    if query and query.lower() not in skill.name.lower() and \
                       query.lower() not in skill.description.lower():
                        continue
                    if category and skill.category != category:
                        continue
                    results.append(skill)
            except Exception:
                pass
        
        return results

    async def get_skill(self, skill_id: str) -> MarketplaceSkill | None:
        """Get details of a specific skill."""
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.marketplace_url}/api/skills/{skill_id}"
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return MarketplaceSkill(**data)
                    return None
        except Exception as e:
            logger.error(f"Failed to get skill: {e}")
            return None
    
    async def install(self, skill_id: str, version: str = None) -> bool:
        """Install a skill from the marketplace."""
        try:
            import aiohttp
            
            # Get skill info
            skill = await self.get_skill(skill_id)
            if not skill:
                logger.error(f"Skill not found: {skill_id}")
                return False
            
            # Download skill
            download_url = skill.url or f"{self.marketplace_url}/api/skills/{skill_id}/download"
            
            async with aiohttp.ClientSession() as session:
                async with session.get(download_url) as resp:
                    if resp.status != 200:
                        logger.error(f"Failed to download skill: {resp.status}")
                        return False
                    
                    content = await resp.read()
            
            # Install to skills directory
            skills_dir = self.workspace_dir / "skills" / skill.category / skill.name
            skills_dir.mkdir(parents=True, exist_ok=True)
            
            skill_file = skills_dir / "SKILL.md"
            skill_file.write_bytes(content)
            
            # Update installed registry
            self._installed[skill_id] = {
                "name": skill.name,
                "version": version or skill.version,
                "installed_at": datetime.utcnow().isoformat(),
                "path": str(skills_dir),
            }
            self._save_installed()
            
            logger.info(f"Installed skill: {skill.name} v{skill.version}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to install skill: {e}")
            return False
    
    def uninstall(self, skill_id: str) -> bool:
        """Uninstall a skill."""
        if skill_id not in self._installed:
            return False
        
        try:
            skill_path = Path(self._installed[skill_id]["path"])
            if skill_path.exists():
                shutil.rmtree(skill_path)
            
            del self._installed[skill_id]
            self._save_installed()
            
            logger.info(f"Uninstalled skill: {skill_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to uninstall skill: {e}")
            return False
    
    def list_installed(self) -> list[dict]:
        """List installed marketplace skills."""
        return [
            {"id": k, **v}
            for k, v in self._installed.items()
        ]
    
    async def check_updates(self) -> list[dict]:
        """Check for updates to installed skills."""
        updates = []
        
        for skill_id, info in self._installed.items():
            skill = await self.get_skill(skill_id)
            if skill and skill.version != info.get("version"):
                updates.append({
                    "id": skill_id,
                    "name": info["name"],
                    "current_version": info.get("version"),
                    "latest_version": skill.version,
                })
        
        return updates
    
    async def update(self, skill_id: str) -> bool:
        """Update a skill to the latest version."""
        if skill_id not in self._installed:
            return False
        
        # Uninstall and reinstall
        self.uninstall(skill_id)
        return await self.install(skill_id)
    
    def get_categories(self) -> list[str]:
        """Get available skill categories."""
        return [
            "coding", "devops", "research", "productivity",
            "integrations", "automation", "data", "creative",
        ]
