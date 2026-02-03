"""Skill publisher for sharing skills to the marketplace."""

import json
import logging
import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PublishResult:
    """Result of publishing a skill."""
    success: bool
    skill_id: str | None = None
    url: str | None = None
    error: str | None = None


class SkillPublisher:
    """Publishes skills to the Farabi marketplace."""
    
    def __init__(self, workspace_dir: Path, marketplace_url: str, api_key: str = None):
        self.workspace_dir = workspace_dir
        self.marketplace_url = marketplace_url
        self.api_key = api_key
    
    def validate_skill(self, skill_path: Path) -> tuple[bool, list[str]]:
        """Validate a skill before publishing."""
        errors = []
        
        skill_file = skill_path / "SKILL.md"
        if not skill_file.exists():
            errors.append("SKILL.md not found")
            return False, errors
        
        content = skill_file.read_text()
        
        # Check for required frontmatter
        if not content.startswith("---"):
            errors.append("Missing YAML frontmatter")
            return False, errors
        
        # Parse frontmatter
        try:
            import yaml
            parts = content.split("---", 2)
            if len(parts) < 3:
                errors.append("Invalid frontmatter format")
                return False, errors
            
            metadata = yaml.safe_load(parts[1])
            
            required_fields = ["name", "description", "category", "version", "author"]
            for field in required_fields:
                if field not in metadata:
                    errors.append(f"Missing required field: {field}")
            
        except Exception as e:
            errors.append(f"Failed to parse frontmatter: {e}")
        
        return len(errors) == 0, errors
    
    async def publish(self, skill_path: Path) -> PublishResult:
        """Publish a skill to the marketplace."""
        # Validate first
        valid, errors = self.validate_skill(skill_path)
        if not valid:
            return PublishResult(success=False, error="; ".join(errors))
        
        if not self.api_key:
            return PublishResult(success=False, error="API key required for publishing")
        
        try:
            import aiohttp
            import yaml
            
            skill_file = skill_path / "SKILL.md"
            content = skill_file.read_text()
            
            # Parse metadata
            parts = content.split("---", 2)
            metadata = yaml.safe_load(parts[1])
            
            # Generate skill ID
            skill_id = hashlib.sha256(
                f"{metadata['author']}/{metadata['name']}".encode()
            ).hexdigest()[:16]
            
            # Prepare payload
            payload = {
                "id": skill_id,
                "name": metadata["name"],
                "description": metadata["description"],
                "category": metadata["category"],
                "version": metadata["version"],
                "author": metadata["author"],
                "tags": metadata.get("tags", []),
                "content": content,
            }
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.marketplace_url}/api/skills/publish",
                    json=payload,
                    headers=headers,
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return PublishResult(
                            success=True,
                            skill_id=skill_id,
                            url=data.get("url", f"{self.marketplace_url}/skills/{skill_id}"),
                        )
                    else:
                        error = await resp.text()
                        return PublishResult(success=False, error=error)
                        
        except Exception as e:
            return PublishResult(success=False, error=str(e))
    
    def package_skill(self, skill_path: Path, output_path: Path = None) -> Path:
        """Package a skill for distribution."""
        import tarfile
        
        if output_path is None:
            output_path = skill_path.parent / f"{skill_path.name}.tar.gz"
        
        with tarfile.open(output_path, "w:gz") as tar:
            tar.add(skill_path, arcname=skill_path.name)
        
        return output_path
