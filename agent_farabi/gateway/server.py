"""WebSocket gateway server for IDE extensions."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Callable
import threading

logger = logging.getLogger(__name__)

try:
    import websockets
    from websockets.server import serve
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    logger.warning("websockets not installed. Run: pip install websockets")


class GatewayServer:
    """WebSocket server for IDE extension communication."""
    
    def __init__(self, workspace_dir: Path, host: str = "127.0.0.1", port: int = 18789):
        if not WEBSOCKETS_AVAILABLE:
            raise ImportError("websockets required. Install with: pip install websockets")
        
        self.workspace_dir = workspace_dir
        self.host = host
        self.port = port
        self._agent = None
        self._skills_registry = None
        self._memory_manager = None
        self._webhook_server = None
        self._trigger_manager = None
        self._marketplace = None
        self._server = None
        self._loop = None

    def _get_agent(self):
        if self._agent is None:
            from ..config import load_config
            from ..agent import Agent
            config = load_config()
            config.workspace_dir = self.workspace_dir
            self._agent = Agent(config)
        return self._agent
    
    def _get_skills_registry(self):
        if self._skills_registry is None:
            from ..skills import SkillRegistry
            self._skills_registry = SkillRegistry(self.workspace_dir)
            self._skills_registry.initialize()
        return self._skills_registry
    
    def _get_memory_manager(self):
        if self._memory_manager is None:
            from ..memory import MemoryManager
            self._memory_manager = MemoryManager(self.workspace_dir)
        return self._memory_manager
    
    def _get_marketplace(self):
        if self._marketplace is None:
            from ..marketplace import MultiMarketplace
            self._marketplace = MultiMarketplace(self.workspace_dir)
        return self._marketplace
    
    async def handle_request(self, method: str, params: dict) -> dict:
        """Handle incoming JSON-RPC request."""
        handlers = {
            "initialize": self._handle_initialize,
            "chat": self._handle_chat,
            "chat/history": self._handle_chat_history,
            "skills/list": self._handle_skills_list,
            "skills/enable": self._handle_skills_enable,
            "skills/disable": self._handle_skills_disable,
            "marketplace/search": self._handle_marketplace_search,
            "marketplace/install": self._handle_marketplace_install,
            "memory/list": self._handle_memory_list,
            "memory/add": self._handle_memory_add,
            "memory/delete": self._handle_memory_delete,
            "webhooks/list": self._handle_webhooks_list,
            "webhooks/create": self._handle_webhooks_create,
            "webhooks/delete": self._handle_webhooks_delete,
            "webhooks/toggle": self._handle_webhooks_toggle,
            "webhooks/url": self._handle_webhooks_url,
            "triggers/list": self._handle_triggers_list,
            "triggers/create": self._handle_triggers_create,
            "triggers/delete": self._handle_triggers_delete,
            "triggers/toggle": self._handle_triggers_toggle,
            "status": self._handle_status,
        }
        
        handler = handlers.get(method)
        if handler:
            return await handler(params)
        return {"error": {"code": -32601, "message": f"Method not found: {method}"}}

    async def _handle_initialize(self, params: dict) -> dict:
        """Initialize agent with config."""
        provider = params.get("provider", "bedrock")
        model = params.get("model")
        
        # Update agent config if needed
        agent = self._get_agent()
        if model:
            agent.config.model.model_id = model
        
        return {"success": True, "provider": provider, "model": model}
    
    async def _handle_chat(self, params: dict) -> dict:
        """Handle chat message."""
        message = params.get("message", "")
        if not message:
            return {"error": {"code": -32602, "message": "Message required"}}
        
        agent = self._get_agent()
        response = agent.chat(message)
        return {"response": response.text, "tool_calls": response.tool_calls}
    
    async def _handle_chat_history(self, params: dict) -> dict:
        """Get chat history."""
        agent = self._get_agent()
        return {"messages": agent.get_history()}
    
    async def _handle_skills_list(self, params: dict) -> dict:
        """List all skills."""
        registry = self._get_skills_registry()
        skills = registry.list_skills()
        return {"skills": skills}
    
    async def _handle_skills_enable(self, params: dict) -> dict:
        """Enable a skill."""
        skill_id = params.get("skillId")
        if not skill_id:
            return {"error": {"code": -32602, "message": "skillId required"}}
        
        registry = self._get_skills_registry()
        success = registry.enable_skill(skill_id)
        return {"success": success}
    
    async def _handle_skills_disable(self, params: dict) -> dict:
        """Disable a skill."""
        skill_id = params.get("skillId")
        if not skill_id:
            return {"error": {"code": -32602, "message": "skillId required"}}
        
        registry = self._get_skills_registry()
        success = registry.disable_skill(skill_id)
        return {"success": success}
    
    async def _handle_marketplace_search(self, params: dict) -> dict:
        """Search marketplace."""
        query = params.get("query", "")
        source = params.get("source")
        
        marketplace = self._get_marketplace()
        results = await marketplace.search(query, source=source)
        return {"skills": results}
    
    async def _handle_marketplace_install(self, params: dict) -> dict:
        """Install skill from marketplace."""
        skill_id = params.get("skillId")
        if not skill_id:
            return {"error": {"code": -32602, "message": "skillId required"}}
        
        marketplace = self._get_marketplace()
        success = await marketplace.install(skill_id)
        return {"success": success}

    async def _handle_memory_list(self, params: dict) -> dict:
        """List memories."""
        mem_type = params.get("type")
        limit = params.get("limit", 50)
        
        manager = self._get_memory_manager()
        from ..memory import MemoryType
        mt = MemoryType(mem_type) if mem_type else None
        memories = manager.recall(mem_type=mt, limit=limit)
        
        return {"memories": [
            {"id": m.id, "type": m.type.value, "content": m.content, 
             "importance": m.importance, "created_at": m.created_at.isoformat()}
            for m in memories
        ]}
    
    async def _handle_memory_add(self, params: dict) -> dict:
        """Add a memory."""
        content = params.get("content")
        mem_type = params.get("type", "fact")
        importance = params.get("importance", 0.5)
        
        if not content:
            return {"error": {"code": -32602, "message": "content required"}}
        
        manager = self._get_memory_manager()
        from ..memory import MemoryType
        memory = manager.remember(content, MemoryType(mem_type), importance=importance)
        return {"id": memory.id}
    
    async def _handle_memory_delete(self, params: dict) -> dict:
        """Delete a memory."""
        memory_id = params.get("memoryId")
        if not memory_id:
            return {"error": {"code": -32602, "message": "memoryId required"}}
        
        manager = self._get_memory_manager()
        success = manager.forget(memory_id)
        return {"success": success}
    
    async def _handle_webhooks_list(self, params: dict) -> dict:
        """List webhooks."""
        # Placeholder - would integrate with webhooks module
        return {"webhooks": []}
    
    async def _handle_webhooks_create(self, params: dict) -> dict:
        """Create a webhook."""
        return {"id": "", "success": False, "message": "Not implemented"}
    
    async def _handle_webhooks_delete(self, params: dict) -> dict:
        """Delete a webhook."""
        return {"success": False}
    
    async def _handle_webhooks_toggle(self, params: dict) -> dict:
        """Toggle webhook enabled state."""
        return {"success": False}
    
    async def _handle_webhooks_url(self, params: dict) -> dict:
        """Get webhook URL."""
        return {"url": ""}
    
    async def _handle_triggers_list(self, params: dict) -> dict:
        """List triggers."""
        return {"triggers": []}
    
    async def _handle_triggers_create(self, params: dict) -> dict:
        """Create a trigger."""
        return {"id": "", "success": False}
    
    async def _handle_triggers_delete(self, params: dict) -> dict:
        """Delete a trigger."""
        return {"success": False}
    
    async def _handle_triggers_toggle(self, params: dict) -> dict:
        """Toggle trigger enabled state."""
        return {"success": False}
    
    async def _handle_status(self, params: dict) -> dict:
        """Get agent status."""
        registry = self._get_skills_registry()
        manager = self._get_memory_manager()
        
        return {
            "running": True,
            "provider": "bedrock",
            "model": self._get_agent().config.model.model_id,
            "skillCount": len(registry.get_enabled_skills()),
            "memoryCount": manager.get_stats().get("total_memories", 0),
            "webhookCount": 0,
            "triggerCount": 0,
        }

    async def _handle_connection(self, websocket):
        """Handle WebSocket connection."""
        logger.info(f"Client connected: {websocket.remote_address}")
        
        try:
            async for message in websocket:
                try:
                    request = json.loads(message)
                    request_id = request.get("id")
                    method = request.get("method", "")
                    params = request.get("params", {})
                    
                    result = await self.handle_request(method, params)
                    
                    response = {
                        "jsonrpc": "2.0",
                        "id": request_id,
                    }
                    
                    if "error" in result:
                        response["error"] = result["error"]
                    else:
                        response["result"] = result
                    
                    await websocket.send(json.dumps(response))
                    
                except json.JSONDecodeError:
                    await websocket.send(json.dumps({
                        "jsonrpc": "2.0",
                        "error": {"code": -32700, "message": "Parse error"}
                    }))
                except Exception as e:
                    logger.error(f"Error handling request: {e}")
                    await websocket.send(json.dumps({
                        "jsonrpc": "2.0",
                        "error": {"code": -32603, "message": str(e)}
                    }))
        except websockets.exceptions.ConnectionClosed:
            logger.info(f"Client disconnected: {websocket.remote_address}")
    
    async def _run_server(self):
        """Run the WebSocket server."""
        async with serve(self._handle_connection, self.host, self.port):
            logger.info(f"Gateway server running on ws://{self.host}:{self.port}")
            await asyncio.Future()  # Run forever
    
    def start(self, blocking: bool = True):
        """Start the gateway server."""
        print(f"\n🔌 agent_Farabi Gateway Server")
        print(f"   WebSocket: ws://{self.host}:{self.port}")
        print(f"   Press Ctrl+C to stop\n")
        
        if blocking:
            try:
                asyncio.run(self._run_server())
            except KeyboardInterrupt:
                print("\n✅ Gateway stopped")
        else:
            self._loop = asyncio.new_event_loop()
            thread = threading.Thread(target=self._run_in_thread, daemon=True)
            thread.start()
            return thread
    
    def _run_in_thread(self):
        """Run server in a thread."""
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._run_server())
    
    def stop(self):
        """Stop the gateway server."""
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)


def run_gateway(workspace_dir: Path, host: str = "127.0.0.1", port: int = 18789):
    """Convenience function to run the gateway server."""
    server = GatewayServer(workspace_dir, host, port)
    server.start(blocking=True)
