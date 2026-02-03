"""MCP Client - connects to MCP servers and exposes their tools."""

import json
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
import asyncio

logger = logging.getLogger(__name__)


@dataclass
class MCPTool:
    """Represents a tool from an MCP server."""
    name: str
    description: str
    input_schema: dict
    server_name: str
    
    def to_anthropic_tool(self) -> dict:
        return {
            "name": f"{self.server_name}__{self.name}",
            "description": f"[{self.server_name}] {self.description}",
            "input_schema": self.input_schema,
        }


@dataclass
class MCPPrompt:
    """Represents a prompt from an MCP server."""
    name: str
    description: str
    arguments: list[dict] = field(default_factory=list)
    server_name: str = ""


@dataclass
class MCPResource:
    """Represents a resource from an MCP server."""
    uri: str
    name: str
    description: str = ""
    mime_type: str = "text/plain"
    server_name: str = ""


class MCPClient:
    """Client for connecting to MCP servers via stdio or HTTP."""
    
    def __init__(self, name: str, config: dict):
        self.name = name
        self.config = config
        self._process: subprocess.Popen | None = None
        self._tools: list[MCPTool] = []
        self._prompts: list[MCPPrompt] = []
        self._resources: list[MCPResource] = []
        self._request_id = 0
        self._connected = False
    
    @property
    def transport(self) -> str:
        """Get transport type (stdio or http)."""
        if "url" in self.config:
            return "http"
        return "stdio"
    
    async def connect(self) -> bool:
        """Connect to the MCP server."""
        if self.transport == "stdio":
            return await self._connect_stdio()
        else:
            return await self._connect_http()
    
    async def _connect_stdio(self) -> bool:
        """Connect via stdio transport."""
        command = self.config.get("command")
        args = self.config.get("args", [])
        env = self.config.get("env", {})
        
        if not command:
            logger.error(f"MCP server {self.name}: no command specified")
            return False
        
        try:
            import os
            full_env = {**os.environ, **env}
            
            self._process = subprocess.Popen(
                [command] + args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=full_env,
                text=True,
            )
            
            # Initialize MCP connection
            await self._send_initialize()
            self._connected = True
            
            # Get capabilities
            await self._fetch_tools()
            await self._fetch_prompts()
            await self._fetch_resources()
            
            logger.info(f"MCP server {self.name} connected: {len(self._tools)} tools")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to MCP server {self.name}: {e}")
            return False
    
    async def _connect_http(self) -> bool:
        """Connect via HTTP/SSE transport."""
        url = self.config.get("url")
        if not url:
            return False
        
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                # Test connection
                async with session.get(f"{url}/health") as resp:
                    if resp.status == 200:
                        self._connected = True
                        await self._fetch_tools_http(session, url)
                        return True
        except ImportError:
            logger.warning("aiohttp not installed for HTTP MCP transport")
        except Exception as e:
            logger.error(f"Failed to connect to MCP server {self.name}: {e}")
        
        return False
    
    async def _send_initialize(self) -> dict:
        """Send MCP initialize request."""
        return await self._send_request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {},
                "prompts": {},
                "resources": {},
            },
            "clientInfo": {
                "name": "farabi",
                "version": "0.1.0",
            }
        })
    
    async def _send_request(self, method: str, params: dict = None) -> dict:
        """Send a JSON-RPC request to the MCP server."""
        if not self._process:
            return {}
        
        self._request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self._request_id,
            "method": method,
        }
        if params:
            request["params"] = params
        
        try:
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()
            
            response_line = self._process.stdout.readline()
            if response_line:
                return json.loads(response_line)
        except Exception as e:
            logger.error(f"MCP request failed: {e}")
        
        return {}
    
    async def _fetch_tools(self) -> None:
        """Fetch available tools from the server."""
        response = await self._send_request("tools/list")
        tools = response.get("result", {}).get("tools", [])
        
        self._tools = [
            MCPTool(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("inputSchema", {"type": "object", "properties": {}}),
                server_name=self.name,
            )
            for t in tools
        ]
    
    async def _fetch_tools_http(self, session, url: str) -> None:
        """Fetch tools via HTTP."""
        try:
            async with session.post(f"{url}/tools/list") as resp:
                data = await resp.json()
                tools = data.get("tools", [])
                self._tools = [
                    MCPTool(
                        name=t["name"],
                        description=t.get("description", ""),
                        input_schema=t.get("inputSchema", {}),
                        server_name=self.name,
                    )
                    for t in tools
                ]
        except Exception as e:
            logger.error(f"Failed to fetch tools: {e}")
    
    async def _fetch_prompts(self) -> None:
        """Fetch available prompts from the server."""
        response = await self._send_request("prompts/list")
        prompts = response.get("result", {}).get("prompts", [])
        
        self._prompts = [
            MCPPrompt(
                name=p["name"],
                description=p.get("description", ""),
                arguments=p.get("arguments", []),
                server_name=self.name,
            )
            for p in prompts
        ]
    
    async def _fetch_resources(self) -> None:
        """Fetch available resources from the server."""
        response = await self._send_request("resources/list")
        resources = response.get("result", {}).get("resources", [])
        
        self._resources = [
            MCPResource(
                uri=r["uri"],
                name=r.get("name", r["uri"]),
                description=r.get("description", ""),
                mime_type=r.get("mimeType", "text/plain"),
                server_name=self.name,
            )
            for r in resources
        ]
    
    async def call_tool(self, tool_name: str, arguments: dict) -> Any:
        """Call a tool on the MCP server."""
        response = await self._send_request("tools/call", {
            "name": tool_name,
            "arguments": arguments,
        })
        
        result = response.get("result", {})
        content = result.get("content", [])
        
        # Extract text content
        texts = [c.get("text", "") for c in content if c.get("type") == "text"]
        return "\n".join(texts) if texts else str(result)
    
    async def get_prompt(self, prompt_name: str, arguments: dict = None) -> str:
        """Get a prompt from the MCP server."""
        response = await self._send_request("prompts/get", {
            "name": prompt_name,
            "arguments": arguments or {},
        })
        
        result = response.get("result", {})
        messages = result.get("messages", [])
        
        texts = []
        for msg in messages:
            content = msg.get("content", {})
            if content.get("type") == "text":
                texts.append(content.get("text", ""))
        
        return "\n".join(texts)
    
    async def read_resource(self, uri: str) -> str:
        """Read a resource from the MCP server."""
        response = await self._send_request("resources/read", {"uri": uri})
        
        result = response.get("result", {})
        contents = result.get("contents", [])
        
        texts = [c.get("text", "") for c in contents if "text" in c]
        return "\n".join(texts)
    
    def get_tools(self) -> list[MCPTool]:
        """Get all tools from this server."""
        return self._tools
    
    def get_prompts(self) -> list[MCPPrompt]:
        """Get all prompts from this server."""
        return self._prompts
    
    def get_resources(self) -> list[MCPResource]:
        """Get all resources from this server."""
        return self._resources
    
    async def disconnect(self) -> None:
        """Disconnect from the MCP server."""
        if self._process:
            self._process.terminate()
            self._process = None
        self._connected = False
