"""OpenAI Provider."""

import logging
import os
from typing import Iterator

from .base import LLMProvider, LLMResponse, ToolCall

logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    """OpenAI provider (GPT-4, GPT-4o, etc.)."""
    
    name = "openai"
    
    def __init__(
        self,
        model_id: str = "gpt-4o",
        api_key: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ):
        self.model_id = model_id
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client = None
    
    def _get_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError("openai package required. Install with: pip install openai")
        return self._client
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    def _convert_tools(self, tools: list[dict]) -> list[dict]:
        """Convert Anthropic tool format to OpenAI format."""
        openai_tools = []
        for tool in tools:
            openai_tools.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
                }
            })
        return openai_tools
    
    def _convert_messages(self, messages: list[dict], system: str | None) -> list[dict]:
        """Convert messages to OpenAI format."""
        openai_messages = []
        
        if system:
            openai_messages.append({"role": "system", "content": system})
        
        for msg in messages:
            content = msg["content"]
            if isinstance(content, list):
                # Handle tool results
                for item in content:
                    if item.get("type") == "tool_result":
                        openai_messages.append({
                            "role": "tool",
                            "tool_call_id": item["tool_use_id"],
                            "content": item["content"],
                        })
                    elif item.get("type") == "text":
                        openai_messages.append({
                            "role": msg["role"],
                            "content": item["text"],
                        })
            else:
                openai_messages.append({"role": msg["role"], "content": content})
        
        return openai_messages
    
    def create_message(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        client = self._get_client()
        
        openai_messages = self._convert_messages(messages, system)
        
        request = {
            "model": self.model_id,
            "messages": openai_messages,
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "temperature": kwargs.get("temperature", self.temperature),
        }
        
        if tools:
            request["tools"] = self._convert_tools(tools)
        
        response = client.chat.completions.create(**request)
        
        choice = response.choices[0]
        text = choice.message.content or ""
        tool_calls = []
        
        if choice.message.tool_calls:
            import json
            for tc in choice.message.tool_calls:
                tool_calls.append(ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=json.loads(tc.function.arguments) if tc.function.arguments else {},
                ))
        
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=choice.finish_reason,
            usage={
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
            },
            raw_response=response,
        )
    
    def stream_message(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        **kwargs,
    ) -> Iterator[str]:
        client = self._get_client()
        
        openai_messages = self._convert_messages(messages, system)
        
        request = {
            "model": self.model_id,
            "messages": openai_messages,
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "temperature": kwargs.get("temperature", self.temperature),
            "stream": True,
        }
        
        if tools:
            request["tools"] = self._convert_tools(tools)
        
        stream = client.chat.completions.create(**request)
        
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
