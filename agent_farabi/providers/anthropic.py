"""Anthropic Direct API Provider."""

import logging
import os
from typing import Iterator

from .base import LLMProvider, LLMResponse, ToolCall

logger = logging.getLogger(__name__)


class AnthropicProvider(LLMProvider):
    """Anthropic direct API provider (Claude)."""
    
    name = "anthropic"
    
    def __init__(
        self,
        model_id: str = "claude-3-5-sonnet-20241022",
        api_key: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ):
        self.model_id = model_id
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client = None
    
    def _get_client(self):
        if self._client is None:
            try:
                from anthropic import Anthropic
                self._client = Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError("anthropic package required. Install with: pip install anthropic")
        return self._client
    
    def is_configured(self) -> bool:
        return bool(self.api_key)
    
    def create_message(
        self,
        messages: list[dict],
        system: str | None = None,
        tools: list[dict] | None = None,
        **kwargs,
    ) -> LLMResponse:
        client = self._get_client()
        
        request = {
            "model": self.model_id,
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "messages": messages,
            "temperature": kwargs.get("temperature", self.temperature),
        }
        
        if system:
            request["system"] = system
        if tools:
            request["tools"] = tools
        
        response = client.messages.create(**request)
        
        text = ""
        tool_calls = []
        
        for block in response.content:
            if hasattr(block, "text"):
                text += block.text
            elif hasattr(block, "id") and hasattr(block, "name"):
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input if hasattr(block, "input") else {},
                ))
        
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason=response.stop_reason,
            usage={
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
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
        
        request = {
            "model": self.model_id,
            "max_tokens": kwargs.get("max_tokens", self.max_tokens),
            "messages": messages,
            "temperature": kwargs.get("temperature", self.temperature),
        }
        
        if system:
            request["system"] = system
        if tools:
            request["tools"] = tools
        
        with client.messages.stream(**request) as stream:
            for text in stream.text_stream:
                yield text
