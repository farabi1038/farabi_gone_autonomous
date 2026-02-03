"""Secure Bedrock client wrapper for Anthropic API."""

import logging
import os
from typing import AsyncIterator, Iterator

from anthropic import AnthropicBedrock, AsyncAnthropicBedrock
from anthropic.types import Message, MessageStreamEvent

from .config import AWSConfig, ModelConfig

logger = logging.getLogger(__name__)

# Bedrock API Key endpoints by region
BEDROCK_API_KEY_ENDPOINTS = {
    "us-east-1": "https://bedrock-runtime.us-east-1.amazonaws.com",
    "us-west-2": "https://bedrock-runtime.us-west-2.amazonaws.com",
    "eu-west-1": "https://bedrock-runtime.eu-west-1.amazonaws.com",
    "ap-northeast-1": "https://bedrock-runtime.ap-northeast-1.amazonaws.com",
}


class BedrockAPIKeyClient:
    """Client for Bedrock using API Key (bearer token) authentication."""
    
    def __init__(self, bearer_token: str, base_url: str, region: str):
        self.bearer_token = bearer_token
        self.base_url = base_url
        self.region = region
        self._session = None
    
    @property
    def messages(self):
        return BedrockAPIKeyMessages(self)
    
    def _get_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.bearer_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }


class BedrockAPIKeyMessages:
    """Messages API for Bedrock API Key client."""
    
    def __init__(self, client: BedrockAPIKeyClient):
        self.client = client
    
    def create(self, **kwargs) -> Message:
        import json
        import urllib.request
        import urllib.error
        
        model = kwargs.pop("model")
        
        # Use Converse API which is better supported with API keys
        url = f"{self.client.base_url}/model/{model}/converse"
        
        # Convert messages to Converse format
        messages = kwargs.get("messages", [])
        converse_messages = []
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                converse_messages.append({
                    "role": msg["role"],
                    "content": [{"text": content}]
                })
            elif isinstance(content, list):
                # Handle complex content (tool results, etc.)
                converse_content = []
                for item in content:
                    if isinstance(item, dict):
                        if item.get("type") == "text":
                            converse_content.append({"text": item.get("text", "")})
                        elif item.get("type") == "tool_result":
                            converse_content.append({
                                "toolResult": {
                                    "toolUseId": item.get("tool_use_id"),
                                    "content": [{"text": str(item.get("content", ""))}]
                                }
                            })
                        elif item.get("type") == "tool_use":
                            converse_content.append({
                                "toolUse": {
                                    "toolUseId": item.get("id"),
                                    "name": item.get("name"),
                                    "input": item.get("input", {})
                                }
                            })
                    else:
                        converse_content.append({"text": str(item)})
                if converse_content:
                    converse_messages.append({
                        "role": msg["role"],
                        "content": converse_content
                    })
        
        body = {
            "messages": converse_messages,
            "inferenceConfig": {
                "maxTokens": kwargs.get("max_tokens", 4096),
            }
        }
        
        if kwargs.get("system"):
            body["system"] = [{"text": kwargs["system"]}]
        if kwargs.get("temperature") is not None:
            body["inferenceConfig"]["temperature"] = kwargs["temperature"]
        if kwargs.get("top_p") is not None:
            body["inferenceConfig"]["topP"] = kwargs["top_p"]
        
        # Convert tools to Converse format
        if kwargs.get("tools"):
            tool_config = {"tools": []}
            for tool in kwargs["tools"]:
                tool_config["tools"].append({
                    "toolSpec": {
                        "name": tool["name"],
                        "description": tool.get("description", ""),
                        "inputSchema": {"json": tool.get("input_schema", {})}
                    }
                })
            body["toolConfig"] = tool_config
        
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=self.client._get_headers(),
            method="POST"
        )
        
        try:
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8") if e.fp else ""
            logger.error(f"Bedrock API error: {e.code} - {error_body}")
            raise Exception(f"Bedrock API error {e.code}: {error_body}")
        
        # Convert Converse response to Anthropic Message format
        output = data.get("output", {})
        message = output.get("message", {})
        content_blocks = []
        
        for block in message.get("content", []):
            if "text" in block:
                from anthropic.types import TextBlock
                content_blocks.append(TextBlock(type="text", text=block["text"]))
            elif "toolUse" in block:
                from anthropic.types import ToolUseBlock
                tool_use = block["toolUse"]
                content_blocks.append(ToolUseBlock(
                    type="tool_use",
                    id=tool_use.get("toolUseId", ""),
                    name=tool_use.get("name", ""),
                    input=tool_use.get("input", {})
                ))
        
        usage = data.get("usage", {})
        
        return Message(
            id=data.get("ResponseMetadata", {}).get("RequestId", "msg_bedrock"),
            type="message",
            role="assistant",
            content=content_blocks,
            model=model,
            stop_reason=data.get("stopReason", "end_turn"),
            stop_sequence=None,
            usage={"input_tokens": usage.get("inputTokens", 0), "output_tokens": usage.get("outputTokens", 0)},
        )
    
    def stream(self, **kwargs):
        # For streaming, fall back to non-streaming for now
        # Bedrock API Key streaming requires different handling
        return _FakeStream(self.create(**kwargs))


class _FakeStream:
    """Fake stream wrapper for non-streaming responses."""
    
    def __init__(self, message: Message):
        self.message = message
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        pass
    
    def __iter__(self):
        # Yield a single text event with the full response
        from anthropic.types import ContentBlockDelta, TextDelta
        for block in self.message.content:
            if hasattr(block, "text"):
                yield ContentBlockDelta(
                    type="content_block_delta",
                    index=0,
                    delta=TextDelta(type="text_delta", text=block.text)
                )
        yield self.message


class BedrockClient:
    """Synchronous Bedrock client with secure configuration."""
    
    def __init__(self, aws_config: AWSConfig, model_config: ModelConfig):
        self.aws_config = aws_config
        self.model_config = model_config
        self._client: AnthropicBedrock | None = None
    
    @property
    def client(self) -> AnthropicBedrock:
        if self._client is None:
            self._client = self._create_client()
        return self._client
    
    def _create_client(self) -> AnthropicBedrock:
        # Check for Bedrock API Key (bearer token) first
        bearer_token = os.environ.get("AWS_BEARER_TOKEN_BEDROCK")
        if bearer_token:
            logger.info(f"Creating Bedrock client with API Key for region: {self.aws_config.region}")
            # For API Key auth, we use the base Anthropic client with custom base URL
            from anthropic import Anthropic
            base_url = BEDROCK_API_KEY_ENDPOINTS.get(
                self.aws_config.region, 
                f"https://bedrock-runtime.{self.aws_config.region}.amazonaws.com"
            )
            # Return a wrapper that uses bearer token
            return BedrockAPIKeyClient(bearer_token, base_url, self.aws_config.region)
        
        # Fall back to standard AWS credentials
        kwargs: dict = {"aws_region": self.aws_config.region}
        if self.aws_config.access_key_id:
            kwargs["aws_access_key"] = self.aws_config.access_key_id.get_secret_value()
        if self.aws_config.secret_access_key:
            kwargs["aws_secret_key"] = self.aws_config.secret_access_key.get_secret_value()
        if self.aws_config.session_token:
            kwargs["aws_session_token"] = self.aws_config.session_token.get_secret_value()
        if self.aws_config.profile_name:
            kwargs["aws_profile"] = self.aws_config.profile_name
        logger.info(f"Creating Bedrock client for region: {self.aws_config.region}")
        return AnthropicBedrock(**kwargs)
    
    def create_message(
        self, messages: list[dict], system: str | None = None, tools: list[dict] | None = None,
    ) -> Message:
        kwargs: dict = {
            "model": self.model_config.model_id,
            "max_tokens": self.model_config.max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        elif self.model_config.system_prompt:
            kwargs["system"] = self.model_config.system_prompt
        if tools:
            kwargs["tools"] = tools
        kwargs["temperature"] = self.model_config.temperature
        kwargs["top_p"] = self.model_config.top_p
        logger.debug(f"Creating message with model: {self.model_config.model_id}")
        return self.client.messages.create(**kwargs)
    
    def stream_message(
        self, messages: list[dict], system: str | None = None, tools: list[dict] | None = None,
    ) -> Iterator[MessageStreamEvent]:
        kwargs: dict = {
            "model": self.model_config.model_id,
            "max_tokens": self.model_config.max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        elif self.model_config.system_prompt:
            kwargs["system"] = self.model_config.system_prompt
        if tools:
            kwargs["tools"] = tools
        kwargs["temperature"] = self.model_config.temperature
        kwargs["top_p"] = self.model_config.top_p
        with self.client.messages.stream(**kwargs) as stream:
            for event in stream:
                yield event


class AsyncBedrockClient:
    """Asynchronous Bedrock client with secure configuration."""
    
    def __init__(self, aws_config: AWSConfig, model_config: ModelConfig):
        self.aws_config = aws_config
        self.model_config = model_config
        self._client: AsyncAnthropicBedrock | None = None
    
    @property
    def client(self) -> AsyncAnthropicBedrock:
        if self._client is None:
            self._client = self._create_client()
        return self._client
    
    def _create_client(self) -> AsyncAnthropicBedrock:
        kwargs: dict = {"aws_region": self.aws_config.region}
        if self.aws_config.access_key_id:
            kwargs["aws_access_key"] = self.aws_config.access_key_id.get_secret_value()
        if self.aws_config.secret_access_key:
            kwargs["aws_secret_key"] = self.aws_config.secret_access_key.get_secret_value()
        if self.aws_config.session_token:
            kwargs["aws_session_token"] = self.aws_config.session_token.get_secret_value()
        if self.aws_config.profile_name:
            kwargs["aws_profile"] = self.aws_config.profile_name
        logger.info(f"Creating async Bedrock client for region: {self.aws_config.region}")
        return AsyncAnthropicBedrock(**kwargs)
    
    async def create_message(
        self, messages: list[dict], system: str | None = None, tools: list[dict] | None = None,
    ) -> Message:
        kwargs: dict = {
            "model": self.model_config.model_id,
            "max_tokens": self.model_config.max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        elif self.model_config.system_prompt:
            kwargs["system"] = self.model_config.system_prompt
        if tools:
            kwargs["tools"] = tools
        kwargs["temperature"] = self.model_config.temperature
        kwargs["top_p"] = self.model_config.top_p
        logger.debug(f"Creating async message with model: {self.model_config.model_id}")
        return await self.client.messages.create(**kwargs)
    
    async def stream_message(
        self, messages: list[dict], system: str | None = None, tools: list[dict] | None = None,
    ) -> AsyncIterator[MessageStreamEvent]:
        kwargs: dict = {
            "model": self.model_config.model_id,
            "max_tokens": self.model_config.max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        elif self.model_config.system_prompt:
            kwargs["system"] = self.model_config.system_prompt
        if tools:
            kwargs["tools"] = tools
        kwargs["temperature"] = self.model_config.temperature
        kwargs["top_p"] = self.model_config.top_p
        async with self.client.messages.stream(**kwargs) as stream:
            async for event in stream:
                yield event
    
    async def close(self) -> None:
        if self._client:
            await self._client.close()
