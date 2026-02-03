"""Agent Loader - load agents from YAML/Markdown files."""

import logging
import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AgentDefinition:
    """Definition of an agent from config file."""
    name: str
    model: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    instructions: str = ""
    temperature: float = 0.7
    max_tokens: int = 4096
    mcp_servers: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    path: Path | None = None


class AgentLoader:
    """Load agent definitions from YAML or Markdown files."""
    
    def __init__(self, config_dir: Path | None = None):
        self.config_dir = config_dir
        self._agents: dict[str, AgentDefinition] = {}
    
    def load_yaml(self, path: Path) -> dict[str, AgentDefinition]:
        """Load agents from a YAML config file (farabi.yaml)."""
        if not path.exists():
            return {}
        
        try:
            content = yaml.safe_load(path.read_text())
            agents_config = content.get("agents", {})
            
            for name, config in agents_config.items():
                agent = AgentDefinition(
                    name=config.get("name", name),
                    model=config.get("model", "anthropic.claude-3-5-sonnet-20241022-v2:0"),
                    instructions=config.get("instructions", ""),
                    temperature=config.get("temperature", 0.7),
                    max_tokens=config.get("maxTokens", 4096),
                    mcp_servers=config.get("mcpServers", []),
                    tools=config.get("tools", []),
                    skills=config.get("skills", []),
                    metadata=config.get("metadata", {}),
                    path=path,
                )
                self._agents[name] = agent
            
            logger.info(f"Loaded {len(self._agents)} agents from {path}")
            return self._agents
            
        except Exception as e:
            logger.error(f"Failed to load agents from {path}: {e}")
            return {}
    
    def load_markdown(self, path: Path) -> AgentDefinition | None:
        """Load an agent from a Markdown file with YAML frontmatter."""
        if not path.exists():
            return None
        
        try:
            content = path.read_text()
            metadata = {}
            instructions = content
            
            # Parse YAML frontmatter
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    metadata = yaml.safe_load(parts[1]) or {}
                    instructions = parts[2].strip()
            
            name = metadata.get("name", path.stem)
            
            agent = AgentDefinition(
                name=name,
                model=metadata.get("model", "anthropic.claude-3-5-sonnet-20241022-v2:0"),
                instructions=instructions,
                temperature=metadata.get("temperature", 0.7),
                max_tokens=metadata.get("maxTokens", 4096),
                mcp_servers=metadata.get("mcpServers", []),
                tools=metadata.get("tools", []),
                skills=metadata.get("skills", []),
                metadata=metadata,
                path=path,
            )
            
            self._agents[name] = agent
            logger.info(f"Loaded agent '{name}' from {path}")
            return agent
            
        except Exception as e:
            logger.error(f"Failed to load agent from {path}: {e}")
            return None
    
    def load_directory(self, directory: Path) -> dict[str, AgentDefinition]:
        """Load all agents from a directory.
        
        Supports:
        - farabi.yaml (single file with multiple agents)
        - agents/*.md (directory with markdown agent files)
        """
        if not directory.exists():
            return {}
        
        # Check for farabi.yaml
        yaml_file = directory / "farabi.yaml"
        if yaml_file.exists():
            self.load_yaml(yaml_file)
        
        # Check for agents directory
        agents_dir = directory / "agents"
        if agents_dir.exists():
            for md_file in agents_dir.glob("*.md"):
                self.load_markdown(md_file)
        
        # Also check for .md files in root
        for md_file in directory.glob("*.md"):
            if md_file.name not in ("README.md", "CHANGELOG.md"):
                self.load_markdown(md_file)
        
        return self._agents
    
    def get_agent(self, name: str) -> AgentDefinition | None:
        """Get an agent by name."""
        return self._agents.get(name)
    
    def list_agents(self) -> list[str]:
        """List all loaded agent names."""
        return list(self._agents.keys())
    
    def get_default_agent(self) -> AgentDefinition | None:
        """Get the default agent (first one or 'main')."""
        if "main" in self._agents:
            return self._agents["main"]
        if self._agents:
            return next(iter(self._agents.values()))
        return None
