"""Core Farabi agent implementation with tool use and conversation management."""

import json
import logging
from dataclasses import dataclass, field
from typing import Callable

from anthropic.types import ToolUseBlock, TextBlock

from .client import BedrockClient
from .config import AgentConfig
from .security import SecurityManager, SecurityError
from .tool_registry import ToolRegistry

logger = logging.getLogger(__name__)


@dataclass
class ConversationMessage:
    """A message in the conversation history."""
    role: str
    content: str | list[dict]
    
    def to_dict(self) -> dict:
        return {"role": self.role, "content": self.content}


@dataclass
class AgentResponse:
    """Response from the agent."""
    text: str
    tool_calls: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=dict)


class Agent:
    """agent_agent_Farabi - Secure AI agent using Amazon Bedrock."""
    
    def __init__(self, config: AgentConfig):
        self.config = config
        self.security = SecurityManager(config.security)
        self.client = BedrockClient(config.aws, config.model)
        self.tools = ToolRegistry(self.security)
        self.history: list[ConversationMessage] = []
        
        self._skills_registry = None
        self._memory_manager = None
        self._init_skills()
        self._init_memory()
        
        self.on_text: Callable[[str], None] | None = None
        self.on_tool_call: Callable[[str, dict], None] | None = None
        self.on_tool_result: Callable[[str, str], None] | None = None
    
    def _init_skills(self) -> None:
        """Initialize the skills system."""
        try:
            from .skills import SkillRegistry
            self._skills_registry = SkillRegistry(self.config.workspace_dir)
            self._skills_registry.initialize()
            logger.info(f"Skills initialized: {len(self._skills_registry.get_enabled_skills())} enabled")
        except Exception as e:
            logger.warning(f"Could not initialize skills: {e}")
    
    def _init_memory(self) -> None:
        """Initialize the memory system."""
        try:
            from .memory import MemoryManager
            self._memory_manager = MemoryManager(self.config.workspace_dir)
            logger.info("Memory system initialized")
        except Exception as e:
            logger.warning(f"Could not initialize memory: {e}")
    
    def get_system_prompt(self) -> str:
        """Get the full system prompt including skills and memory context."""
        base_prompt = self.config.model.system_prompt
        additions = []
        
        # Add skills
        if self._skills_registry:
            skills_prompt = self._skills_registry.get_system_prompt_additions()
            if skills_prompt:
                additions.append(skills_prompt)
        
        # Add memory context
        if self._memory_manager:
            memory_context = self._memory_manager.get_context_summary()
            if memory_context:
                additions.append(f"## User Context (from memory)\n{memory_context}")
        
        if additions:
            return f"{base_prompt}\n\n" + "\n\n".join(additions)
        return base_prompt
    
    @property
    def memory(self):
        """Access the memory manager."""
        return self._memory_manager
    
    def chat(self, user_input: str, stream: bool = False) -> AgentResponse:
        """Process user input and return agent response."""
        if not self.security.check_rate_limit():
            raise SecurityError("Rate limit exceeded. Please wait before sending more messages.")
        
        validated_input = self.security.validate_input(user_input)
        self.history.append(ConversationMessage(role="user", content=validated_input))
        self._trim_history()
        messages = [msg.to_dict() for msg in self.history]
        return self._run_agent_loop(messages)
    
    def _run_agent_loop(self, messages: list[dict], max_iterations: int = 10) -> AgentResponse:
        """Run the agent loop, handling tool calls."""
        all_tool_calls = []
        all_tool_results = []
        final_text = ""
        total_usage = {"input_tokens": 0, "output_tokens": 0}
        current_messages = messages.copy()
        system_prompt = self.get_system_prompt()
        
        for iteration in range(max_iterations):
            logger.debug(f"Agent loop iteration {iteration + 1}")
            
            response = self.client.create_message(
                messages=current_messages,
                tools=self.tools.to_anthropic_tools(),
                system=system_prompt,
            )
            
            if response.usage:
                total_usage["input_tokens"] += response.usage.input_tokens
                total_usage["output_tokens"] += response.usage.output_tokens
            
            assistant_content = []
            has_tool_use = False
            
            for block in response.content:
                if isinstance(block, TextBlock):
                    final_text += block.text
                    assistant_content.append({"type": "text", "text": block.text})
                    if self.on_text:
                        self.on_text(block.text)
                elif isinstance(block, ToolUseBlock):
                    has_tool_use = True
                    tool_call = {"id": block.id, "name": block.name, "input": block.input}
                    all_tool_calls.append(tool_call)
                    assistant_content.append({
                        "type": "tool_use", "id": block.id,
                        "name": block.name, "input": block.input,
                    })
                    if self.on_tool_call:
                        self.on_tool_call(block.name, block.input)
            
            current_messages.append({"role": "assistant", "content": assistant_content})
            
            if not has_tool_use or response.stop_reason == "end_turn":
                break
            
            tool_results_content = []
            for block in response.content:
                if isinstance(block, ToolUseBlock):
                    logger.info(f"Executing tool: {block.name}")
                    result = self.tools.execute(block.name, **block.input)
                    all_tool_results.append({"tool_use_id": block.id, "name": block.name, "result": result})
                    tool_results_content.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
                    if self.on_tool_result:
                        self.on_tool_result(block.name, result)
            
            current_messages.append({"role": "user", "content": tool_results_content})
        
        self.history.append(ConversationMessage(
            role="assistant", content=final_text if final_text else assistant_content,
        ))
        
        return AgentResponse(text=final_text, tool_calls=all_tool_calls, tool_results=all_tool_results, usage=total_usage)
    
    def _trim_history(self) -> None:
        max_messages = self.config.max_history_messages
        if len(self.history) > max_messages:
            self.history = self.history[-max_messages:]
    
    def clear_history(self) -> None:
        self.history.clear()
        logger.info("Conversation history cleared")
    
    def get_history(self) -> list[dict]:
        return [msg.to_dict() for msg in self.history]
    
    def save_history(self, path: str) -> None:
        validated_path = self.security.validate_path(path)
        history_data = {"messages": self.get_history(), "model": self.config.model.model_id}
        validated_path.write_text(json.dumps(history_data, indent=2))
        logger.info(f"History saved to {path}")
    
    def load_history(self, path: str) -> None:
        validated_path = self.security.validate_path(path)
        if not validated_path.exists():
            raise FileNotFoundError(f"History file not found: {path}")
        data = json.loads(validated_path.read_text())
        self.history = [
            ConversationMessage(role=msg["role"], content=msg["content"])
            for msg in data.get("messages", [])
        ]
        logger.info(f"History loaded from {path}")
