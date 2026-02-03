"""Ollama provider for local LLM support."""

import json
import logging
from typing import Any, Generator

from .base import LLMProvider, Message, ToolCall

logger = logging.getLogger(__name__)


class OllamaProvider(LLMProvider):
    """Ollama provider for running local models."""
    
    DEFAULT_MODEL = "llama3.2"
    DEFAULT_HOST = "http://localhost:11434"
    
    def __init__(self, model_id: str = None, host: str = None, **kwargs):
        self.model_id = model_id or self.DEFAULT_MODEL
        self.host = host or self.DEFAULT_HOST
        self._client = None
    
    def _get_client(self):
        """Get or create Ollama client."""
        if self._client is None:
            try:
                import ollama
                self._client = ollama.Client(host=self.host)
            except ImportError:
                raise ImportError("ollama package not installed: pip install ollama")
        return self._client
    
    def is_configured(self) -> bool:
        """Check if Ollama is available."""
        try:
            client = self._get_client()
            client.list()
            return True
        except Exception:
            return False
    
    def list_models(self) -> list[str]:
        """List available local models."""
        try:
            client = self._get_client()
            response = client.list()
            return [m["name"] for m in response.get("models", [])]
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            return []
    
    def pull_model(self, model_name: str) -> bool:
        """Pull a model from Ollama registry."""
        try:
            client = self._get_client()
            client.pull(model_name)
            logger.info(f"Pulled model: {model_name}")
            return True
        except Exception as e:
            logger.error(f"Failed to pull model: {e}")
            return False
    
    def create_message(self, messages: list[dict], tools: list[dict] = None,
                       system: str = None, **kwargs) -> Message:
        """Create a message using Ollama."""
        client = self._get_client()
        
        # Build messages list
        ollama_messages = []
        if system:
            ollama_messages.append({"role": "system", "content": system})
        
        for msg in messages:
            ollama_messages.append({
                "role": msg["role"],
                "content": msg["content"] if isinstance(msg["content"], str) 
                          else json.dumps(msg["content"]),
            })
        
        try:
            response = client.chat(
                model=self.model_id,
                messages=ollama_messages,
                tools=self._convert_tools(tools) if tools else None,
            )
            
            content = []
            tool_calls = []
            
            # Extract text content
            if response.get("message", {}).get("content"):
                content.append({
                    "type": "text",
                    "text": response["message"]["content"],
                })
            
            # Extract tool calls
            for tc in response.get("message", {}).get("tool_calls", []):
                tool_calls.append(ToolCall(
                    id=tc.get("id", f"call_{len(tool_calls)}"),
                    name=tc["function"]["name"],
                    input=tc["function"].get("arguments", {}),
                ))
                content.append({
                    "type": "tool_use",
                    "id": tool_calls[-1].id,
                    "name": tool_calls[-1].name,
                    "input": tool_calls[-1].input,
                })
            
            return Message(
                content=content,
                tool_calls=tool_calls,
                stop_reason="tool_use" if tool_calls else "end_turn",
                usage={
                    "input_tokens": response.get("prompt_eval_count", 0),
                    "output_tokens": response.get("eval_count", 0),
                },
            )
            
        except Exception as e:
            logger.error(f"Ollama chat failed: {e}")
            raise
    
    def _convert_tools(self, tools: list[dict]) -> list[dict]:
        """Convert Anthropic-style tools to Ollama format."""
        if not tools:
            return None
        
        ollama_tools = []
        for tool in tools:
            ollama_tools.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {}),
                },
            })
        return ollama_tools
    
    def stream_message(self, messages: list[dict], tools: list[dict] = None,
                       system: str = None, **kwargs) -> Generator[str, None, None]:
        """Stream a message response."""
        client = self._get_client()
        
        ollama_messages = []
        if system:
            ollama_messages.append({"role": "system", "content": system})
        
        for msg in messages:
            ollama_messages.append({
                "role": msg["role"],
                "content": msg["content"] if isinstance(msg["content"], str)
                          else json.dumps(msg["content"]),
            })
        
        try:
            stream = client.chat(
                model=self.model_id,
                messages=ollama_messages,
                stream=True,
            )
            
            for chunk in stream:
                if chunk.get("message", {}).get("content"):
                    yield chunk["message"]["content"]
                    
        except Exception as e:
            logger.error(f"Ollama stream failed: {e}")
            raise
    
    def embeddings(self, text: str) -> list[float]:
        """Generate embeddings for text."""
        client = self._get_client()
        
        try:
            response = client.embeddings(
                model=self.model_id,
                prompt=text,
            )
            return response.get("embedding", [])
        except Exception as e:
            logger.error(f"Embeddings failed: {e}")
            return []
