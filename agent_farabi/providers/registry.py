"""Provider Registry - auto-detect and manage LLM providers."""

import logging
import os
from typing import Type

from .base import LLMProvider
from .bedrock import BedrockProvider
from .openai import OpenAIProvider
from .anthropic import AnthropicProvider
from .ollama import OllamaProvider

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """Registry for managing LLM providers."""
    
    # Known providers
    PROVIDERS: dict[str, Type[LLMProvider]] = {
        "bedrock": BedrockProvider,
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "ollama": OllamaProvider,
    }
    
    # Model ID to provider mapping
    MODEL_PREFIXES = {
        "anthropic.claude": "bedrock",
        "claude-": "anthropic",
        "gpt-": "openai",
        "o1-": "openai",
        "llama": "ollama",
        "mistral": "ollama",
        "codellama": "ollama",
        "phi": "ollama",
        "gemma": "ollama",
        "qwen": "ollama",
    }
    
    @classmethod
    def get_provider(cls, model_id: str, **kwargs) -> LLMProvider:
        """Get the appropriate provider for a model ID."""
        provider_name = cls._detect_provider(model_id)
        
        if provider_name not in cls.PROVIDERS:
            raise ValueError(f"Unknown provider for model: {model_id}")
        
        provider_class = cls.PROVIDERS[provider_name]
        return provider_class(model_id=model_id, **kwargs)
    
    @classmethod
    def _detect_provider(cls, model_id: str) -> str:
        """Detect provider from model ID."""
        for prefix, provider in cls.MODEL_PREFIXES.items():
            if model_id.startswith(prefix):
                return provider
        
        # Default to bedrock for Anthropic models on AWS
        if "claude" in model_id.lower():
            return "bedrock"
        
        return "openai"  # Default fallback
    
    @classmethod
    def auto_detect(cls) -> LLMProvider | None:
        """Auto-detect available provider based on environment."""
        # Check for API keys in order of preference
        
        # 1. Check Anthropic direct API
        if os.environ.get("ANTHROPIC_API_KEY"):
            logger.info("Using Anthropic direct API")
            return AnthropicProvider()
        
        # 2. Check OpenAI
        if os.environ.get("OPENAI_API_KEY"):
            logger.info("Using OpenAI API")
            return OpenAIProvider()
        
        # 3. Check AWS credentials for Bedrock
        try:
            import boto3
            session = boto3.Session()
            session.client("sts").get_caller_identity()
            logger.info("Using Amazon Bedrock")
            return BedrockProvider()
        except Exception:
            pass
        
        # 4. Check Ollama local server
        try:
            ollama = OllamaProvider()
            if ollama.is_configured():
                logger.info("Using Ollama local models")
                return ollama
        except Exception:
            pass
        
        return None
    
    @classmethod
    def list_available(cls) -> list[dict]:
        """List all available providers and their status."""
        available = []
        
        for name, provider_class in cls.PROVIDERS.items():
            try:
                provider = provider_class()
                available.append({
                    "name": name,
                    "configured": provider.is_configured(),
                    "model": provider.model_id,
                })
            except Exception as e:
                available.append({
                    "name": name,
                    "configured": False,
                    "error": str(e),
                })
        
        return available
    
    @classmethod
    def register_provider(cls, name: str, provider_class: Type[LLMProvider]) -> None:
        """Register a custom provider."""
        cls.PROVIDERS[name] = provider_class
