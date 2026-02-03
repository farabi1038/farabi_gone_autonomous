"""MCP Server - expose Farabi agent as an MCP server."""

import json
import logging
import sys
from typing import Any, Callable
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """Configuration for MCP server."""
    name: str = "farabi"
    version: str = "0.1.0"
    description: str = "agent_agent_Farabi AI Agent"
    
    # Capabilities
    tools_enabled: bool = True
    prompts_enabled: bool = True
    resources_enabled: bool = False


class MCPServer:
    """Expose Farabi agent as an MCP server.
    
    This allows other MCP clients to connect to Farabi and use it as a tool provider.
    """
    
    def __init__(self, config: MCPServerConfig | None = None):
        self.config = config or MCPServerConfig()
        self._tools: dict[str, Callable] = {}
        self._prompts: dict[str, dict] = {}
        self._resources: dict[str, dict] = {}
        self._running = False
    
    def register_tool(
        self,
        name: str,
        description: str,
        input_schema: dict,
        handler: Callable,
    ) -> None:
        """Register a tool to expose via MCP."""
        self._tools[name] = {
            "name": name,
            "description": description,
            "inputSchema": input_schema,
            "handler": handler,
        }
    
    def register_prompt(
        self,
        name: str,
        description: str,
        arguments: list[dict] = None,
        template: str = "",
    ) -> None:
        """Register a prompt to expose via MCP."""
        self._prompts[name] = {
            "name": name,
            "description": description,
            "arguments": arguments or [],
            "template": template,
        }
    
    def register_resource(
        self,
        uri: str,
        name: str,
        description: str = "",
        mime_type: str = "text/plain",
        content_provider: Callable = None,
    ) -> None:
        """Register a resource to expose via MCP."""
        self._resources[uri] = {
            "uri": uri,
            "name": name,
            "description": description,
            "mimeType": mime_type,
            "provider": content_provider,
        }
    
    def _handle_request(self, request: dict) -> dict:
        """Handle an incoming MCP request."""
        method = request.get("method", "")
        params = request.get("params", {})
        request_id = request.get("id")
        
        result = None
        error = None
        
        try:
            if method == "initialize":
                result = self._handle_initialize(params)
            elif method == "tools/list":
                result = self._handle_tools_list()
            elif method == "tools/call":
                result = self._handle_tools_call(params)
            elif method == "prompts/list":
                result = self._handle_prompts_list()
            elif method == "prompts/get":
                result = self._handle_prompts_get(params)
            elif method == "resources/list":
                result = self._handle_resources_list()
            elif method == "resources/read":
                result = self._handle_resources_read(params)
            else:
                error = {"code": -32601, "message": f"Method not found: {method}"}
        except Exception as e:
            error = {"code": -32603, "message": str(e)}
        
        response = {"jsonrpc": "2.0", "id": request_id}
        if error:
            response["error"] = error
        else:
            response["result"] = result
        
        return response
    
    def _handle_initialize(self, params: dict) -> dict:
        """Handle initialize request."""
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {} if self.config.tools_enabled else None,
                "prompts": {} if self.config.prompts_enabled else None,
                "resources": {} if self.config.resources_enabled else None,
            },
            "serverInfo": {
                "name": self.config.name,
                "version": self.config.version,
            }
        }
    
    def _handle_tools_list(self) -> dict:
        """Handle tools/list request."""
        tools = [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": t["inputSchema"],
            }
            for t in self._tools.values()
        ]
        return {"tools": tools}
    
    def _handle_tools_call(self, params: dict) -> dict:
        """Handle tools/call request."""
        name = params.get("name")
        arguments = params.get("arguments", {})
        
        tool = self._tools.get(name)
        if not tool:
            raise ValueError(f"Tool not found: {name}")
        
        handler = tool["handler"]
        result = handler(**arguments)
        
        return {
            "content": [{"type": "text", "text": str(result)}]
        }
    
    def _handle_prompts_list(self) -> dict:
        """Handle prompts/list request."""
        prompts = [
            {
                "name": p["name"],
                "description": p["description"],
                "arguments": p["arguments"],
            }
            for p in self._prompts.values()
        ]
        return {"prompts": prompts}
    
    def _handle_prompts_get(self, params: dict) -> dict:
        """Handle prompts/get request."""
        name = params.get("name")
        arguments = params.get("arguments", {})
        
        prompt = self._prompts.get(name)
        if not prompt:
            raise ValueError(f"Prompt not found: {name}")
        
        template = prompt["template"]
        for key, value in arguments.items():
            template = template.replace(f"{{{key}}}", str(value))
        
        return {
            "messages": [
                {"role": "user", "content": {"type": "text", "text": template}}
            ]
        }
    
    def _handle_resources_list(self) -> dict:
        """Handle resources/list request."""
        resources = [
            {
                "uri": r["uri"],
                "name": r["name"],
                "description": r["description"],
                "mimeType": r["mimeType"],
            }
            for r in self._resources.values()
        ]
        return {"resources": resources}
    
    def _handle_resources_read(self, params: dict) -> dict:
        """Handle resources/read request."""
        uri = params.get("uri")
        
        resource = self._resources.get(uri)
        if not resource:
            raise ValueError(f"Resource not found: {uri}")
        
        provider = resource.get("provider")
        if provider:
            content = provider()
        else:
            content = ""
        
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": resource["mimeType"],
                    "text": content,
                }
            ]
        }
    
    def run_stdio(self) -> None:
        """Run the MCP server using stdio transport."""
        self._running = True
        logger.info(f"MCP Server {self.config.name} started (stdio)")
        
        while self._running:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                
                request = json.loads(line.strip())
                response = self._handle_request(request)
                
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
                
            except json.JSONDecodeError:
                continue
            except KeyboardInterrupt:
                break
            except Exception as e:
                logger.error(f"Error handling request: {e}")
        
        self._running = False
    
    def stop(self) -> None:
        """Stop the MCP server."""
        self._running = False
