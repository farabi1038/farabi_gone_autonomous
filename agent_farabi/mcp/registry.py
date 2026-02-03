"""MCP Registry - manages multiple MCP server connections."""

import json
import logging
import asyncio
from pathlib import Path
from typing import Any

from .client import MCPClient, MCPTool

logger = logging.getLogger(__name__)


class MCPRegistry:
    """Registry for managing MCP server connections."""
    
    def __init__(self, config_path: Path | None = None):
        self.config_path = config_path
        self._clients: dict[str, MCPClient] = {}
        self._config: dict = {}
    
    def load_config(self, config_path: Path | None = None) -> None:
        """Load MCP server configuration from file."""
        path = config_path or self.config_path
        if not path:
            return
        
        if not path.exists():
            logger.debug(f"MCP config not found: {path}")
            return
        
        try:
            content = path.read_text()
            if path.suffix == ".json":
                self._config = json.loads(content)
            elif path.suffix in (".yaml", ".yml"):
                import yaml
                self._config = yaml.safe_load(content)
            
            logger.info(f"Loaded MCP config with {len(self._config.get('mcpServers', {}))} servers")
        except Exception as e:
            logger.error(f"Failed to load MCP config: {e}")
    
    async def connect_all(self) -> None:
        """Connect to all configured MCP servers."""
        servers = self._config.get("mcpServers", {})
        
        for name, config in servers.items():
            if config.get("disabled"):
                logger.debug(f"MCP server {name} is disabled")
                continue
            
            client = MCPClient(name, config)
            if await client.connect():
                self._clients[name] = client
    
    async def connect_server(self, name: str, config: dict) -> bool:
        """Connect to a specific MCP server."""
        client = MCPClient(name, config)
        if await client.connect():
            self._clients[name] = client
            return True
        return False
    
    async def disconnect_all(self) -> None:
        """Disconnect from all MCP servers."""
        for client in self._clients.values():
            await client.disconnect()
        self._clients.clear()
    
    async def disconnect_server(self, name: str) -> bool:
        """Disconnect from a specific MCP server."""
        if name in self._clients:
            await self._clients[name].disconnect()
            del self._clients[name]
            return True
        return False
    
    def get_all_tools(self) -> list[MCPTool]:
        """Get all tools from all connected servers."""
        tools = []
        for client in self._clients.values():
            tools.extend(client.get_tools())
        return tools
    
    def to_anthropic_tools(self) -> list[dict]:
        """Get all MCP tools in Anthropic format."""
        return [tool.to_anthropic_tool() for tool in self.get_all_tools()]
    
    async def call_tool(self, full_name: str, arguments: dict) -> Any:
        """Call an MCP tool by its full name (server__tool)."""
        if "__" not in full_name:
            return f"Invalid tool name format: {full_name}"
        
        server_name, tool_name = full_name.split("__", 1)
        
        client = self._clients.get(server_name)
        if not client:
            return f"MCP server not found: {server_name}"
        
        return await client.call_tool(tool_name, arguments)
    
    def list_servers(self) -> list[dict]:
        """List all connected MCP servers."""
        return [
            {
                "name": name,
                "tools": len(client.get_tools()),
                "prompts": len(client.get_prompts()),
                "resources": len(client.get_resources()),
                "connected": client._connected,
            }
            for name, client in self._clients.items()
        ]
    
    def get_server(self, name: str) -> MCPClient | None:
        """Get a specific MCP client."""
        return self._clients.get(name)
