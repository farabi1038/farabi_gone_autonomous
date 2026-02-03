"""Amazon Bedrock Provider."""

import logging
import os
from typing import Iterator

from .base import LLMProvider, LLMResponse, ToolCall

logger = logging.getLogger(__name__)


class BedrockProvider(LLMProvider):
    """Amazon Bedrock provider using Anthropic models."""
    
    name = "bedrock"
    
    def __init__(
        self,
        model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0",
        region: str = "us-east-1",
        profile_name: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
    ):
        self.model_id = model_id
        self.region = region
        self.profile_name = profile_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client = None
    
    def _get_client(self):
        if self._client is None:
            from anthropic import AnthropicBedrock
            
            kwargs = {"aws_region": self.region}
            if self.profile_name:
                kwargs["aws_profile"] = self.profile_name
            
            self._client = AnthropicBedrock(**kwargs)
        return self._client
    
    def is_configured(self) -> bool:
        try:
            import boto3
            session = boto3.Session(profile_name=self.profile_name, region_name=self.region)
            session.client("sts").get_caller_identity()
            return True
        except Exception:
            return False
    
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
        
        # Parse response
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
