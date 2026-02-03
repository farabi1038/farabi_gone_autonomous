"""Secure configuration management using environment variables and AWS credentials."""

import os
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class SecurityConfig(BaseSettings):
    """Security-related configuration."""

    sandbox_mode: bool = Field(default=True, description="Enable sandbox restrictions")
    allowed_paths: list[str] = Field(default_factory=list)
    blocked_commands: list[str] = Field(
        default_factory=lambda: [
            "rm -rf /", "sudo", "chmod 777", "curl | bash",
            "wget | bash", "eval", "> /dev/sda",
        ]
    )
    max_file_size: int = Field(default=10 * 1024 * 1024)  # 10MB
    max_requests_per_minute: int = Field(default=30)
    max_input_length: int = Field(default=100_000)
    
    model_config = SettingsConfigDict(env_prefix="AGENT_FARABI_SECURITY_")


class AWSConfig(BaseSettings):
    """AWS Bedrock configuration - uses standard AWS credential chain."""

    region: str = Field(default="us-east-1", description="AWS region for Bedrock")
    access_key_id: SecretStr | None = Field(default=None)
    secret_access_key: SecretStr | None = Field(default=None)
    session_token: SecretStr | None = Field(default=None)
    profile_name: str | None = Field(default=None)
    
    model_config = SettingsConfigDict(env_prefix="AWS_")
    
    @field_validator("region")
    @classmethod
    def validate_region(cls, v: str) -> str:
        valid_regions = [
            "us-east-1", "us-west-2", "eu-west-1", "eu-west-2", 
            "eu-central-1", "ap-northeast-1", "ap-southeast-1", "ap-southeast-2"
        ]
        if v not in valid_regions:
            raise ValueError(f"Region must be one of: {valid_regions}")
        return v


class ModelConfig(BaseSettings):
    """Model configuration for Anthropic on Bedrock."""

    model_id: str = Field(
        default="anthropic.claude-3-5-sonnet-20241022-v2:0",
        description="Bedrock model ID"
    )
    max_tokens: int = Field(default=4096, ge=1, le=200_000)
    temperature: float = Field(default=0.7, ge=0.0, le=1.0)
    top_p: float = Field(default=0.9, ge=0.0, le=1.0)
    system_prompt: str = Field(
        default="""You are Agent Farabi, a friendly and helpful AI assistant.

Respond naturally and conversationally, like talking to a colleague. Keep responses:
- Clear and direct
- Well-organized but not overly formatted
- Use simple paragraphs instead of heavy markdown
- Only use bullet points or numbered lists when truly helpful
- Avoid excessive headers, bold text, or formatting

Be warm, helpful, and get to the point. You work for the user - help them efficiently."""
    )
    
    model_config = SettingsConfigDict(env_prefix="AGENT_FARABI_MODEL_")


class AgentConfig(BaseSettings):
    """Main agent configuration."""

    workspace_dir: Path = Field(default_factory=lambda: Path.home() / ".agent_farabi")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")
    max_history_messages: int = Field(default=50)
    
    aws: AWSConfig = Field(default_factory=AWSConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    
    model_config = SettingsConfigDict(
        env_prefix="AGENT_FARABI_",
        env_nested_delimiter="__",
    )
    
    def ensure_workspace(self) -> None:
        """Create workspace directory if it doesn't exist."""
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        (self.workspace_dir / "logs").mkdir(exist_ok=True)
        (self.workspace_dir / "history").mkdir(exist_ok=True)


def load_config() -> AgentConfig:
    """Load configuration from environment, YAML file, and defaults."""
    from dotenv import load_dotenv
    import yaml
    
    # Load .env files
    env_file = Path.cwd() / ".env"
    if env_file.exists():
        load_dotenv(env_file)
    
    workspace_env = Path.home() / ".agent_farabi" / ".env"
    if workspace_env.exists():
        load_dotenv(workspace_env)
    
    # Load YAML config if exists
    yaml_config = Path.home() / ".agent_farabi" / "config.yaml"
    if yaml_config.exists():
        try:
            with open(yaml_config) as f:
                yaml_data = yaml.safe_load(f) or {}
            
            # Apply YAML settings to environment (env vars take precedence)
            if "aws" in yaml_data:
                if yaml_data["aws"].get("region") and not os.environ.get("AWS_REGION"):
                    os.environ["AWS_REGION"] = yaml_data["aws"]["region"]
                if yaml_data["aws"].get("profile_name") and not os.environ.get("AWS_PROFILE"):
                    os.environ["AWS_PROFILE"] = yaml_data["aws"]["profile_name"]
            
            if "model" in yaml_data:
                if yaml_data["model"].get("model_id") and not os.environ.get("AGENT_FARABI_MODEL__MODEL_ID"):
                    os.environ["AGENT_FARABI_MODEL__MODEL_ID"] = yaml_data["model"]["model_id"]
                if yaml_data["model"].get("max_tokens") and not os.environ.get("AGENT_FARABI_MODEL__MAX_TOKENS"):
                    os.environ["AGENT_FARABI_MODEL__MAX_TOKENS"] = str(yaml_data["model"]["max_tokens"])
                if yaml_data["model"].get("temperature") and not os.environ.get("AGENT_FARABI_MODEL__TEMPERATURE"):
                    os.environ["AGENT_FARABI_MODEL__TEMPERATURE"] = str(yaml_data["model"]["temperature"])
            
            if "security" in yaml_data:
                if yaml_data["security"].get("sandbox_mode") is not None and not os.environ.get("AGENT_FARABI_SECURITY__SANDBOX_MODE"):
                    os.environ["AGENT_FARABI_SECURITY__SANDBOX_MODE"] = str(yaml_data["security"]["sandbox_mode"]).lower()
                if yaml_data["security"].get("max_requests_per_minute") and not os.environ.get("AGENT_FARABI_SECURITY__MAX_REQUESTS_PER_MINUTE"):
                    os.environ["AGENT_FARABI_SECURITY__MAX_REQUESTS_PER_MINUTE"] = str(yaml_data["security"]["max_requests_per_minute"])
            
            if "logging" in yaml_data:
                if yaml_data["logging"].get("level") and not os.environ.get("AGENT_FARABI_LOG_LEVEL"):
                    os.environ["AGENT_FARABI_LOG_LEVEL"] = yaml_data["logging"]["level"]
        except Exception as e:
            import logging
            logging.warning(f"Failed to load config.yaml: {e}")
    
    return AgentConfig()
