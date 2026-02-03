"""Context window management with auto-compression."""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ContextStats:
    """Statistics about context usage."""
    total_tokens: int
    max_tokens: int
    usage_percent: float
    messages_count: int
    compressed: bool = False


class ContextCompressor:
    """Manages context window with auto-compression."""
    
    # Approximate tokens per character (conservative estimate)
    CHARS_PER_TOKEN = 4
    
    def __init__(self, max_tokens: int = 100000, compression_threshold: float = 0.8):
        self.max_tokens = max_tokens
        self.compression_threshold = compression_threshold
        self._compression_count = 0
    
    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        return len(text) // self.CHARS_PER_TOKEN
    
    def estimate_messages_tokens(self, messages: list[dict]) -> int:
        """Estimate total tokens in messages."""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += self.estimate_tokens(content)
            elif isinstance(content, list):
                for item in content:
                    if isinstance(item, dict):
                        total += self.estimate_tokens(json.dumps(item))
        return total
    
    def get_stats(self, messages: list[dict], system_prompt: str = "") -> ContextStats:
        """Get context usage statistics."""
        system_tokens = self.estimate_tokens(system_prompt)
        messages_tokens = self.estimate_messages_tokens(messages)
        total = system_tokens + messages_tokens
        
        return ContextStats(
            total_tokens=total,
            max_tokens=self.max_tokens,
            usage_percent=total / self.max_tokens,
            messages_count=len(messages),
        )
    
    def needs_compression(self, messages: list[dict], system_prompt: str = "") -> bool:
        """Check if context needs compression."""
        stats = self.get_stats(messages, system_prompt)
        return stats.usage_percent >= self.compression_threshold
    
    def compress(self, messages: list[dict], system_prompt: str = "",
                 target_ratio: float = 0.5) -> tuple[list[dict], str]:
        """Compress context to fit within limits."""
        stats = self.get_stats(messages, system_prompt)
        
        if stats.usage_percent < self.compression_threshold:
            return messages, ""
        
        logger.info(f"Compressing context: {stats.usage_percent:.0%} usage")
        self._compression_count += 1
        
        compressed_messages = []
        summary_parts = []
        
        # Keep recent messages intact
        recent_count = min(10, len(messages) // 3)
        recent_messages = messages[-recent_count:] if recent_count > 0 else []
        older_messages = messages[:-recent_count] if recent_count > 0 else messages
        
        # Summarize older messages
        if older_messages:
            summary = self._summarize_messages(older_messages)
            summary_parts.append(summary)
            
            # Add summary as a system message
            compressed_messages.append({
                "role": "user",
                "content": f"[Previous conversation summary: {summary}]",
            })
        
        # Add recent messages
        compressed_messages.extend(recent_messages)
        
        # Compress individual long messages
        compressed_messages = [
            self._compress_message(msg) for msg in compressed_messages
        ]
        
        compression_note = f"Context compressed ({self._compression_count}x). " \
                          f"Summarized {len(older_messages)} older messages."
        
        return compressed_messages, compression_note
    
    def _summarize_messages(self, messages: list[dict]) -> str:
        """Create a summary of messages."""
        summaries = []
        
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            
            if isinstance(content, str):
                # Extract key points
                text = content[:500]
            elif isinstance(content, list):
                # Handle tool use
                text = "Tool interactions"
            else:
                text = str(content)[:200]
            
            # Compress to key points
            if len(text) > 100:
                text = text[:100] + "..."
            
            summaries.append(f"{role}: {text}")
        
        return " | ".join(summaries[:10])
    
    def _compress_message(self, message: dict) -> dict:
        """Compress a single message if too long."""
        content = message.get("content", "")
        
        if isinstance(content, str):
            tokens = self.estimate_tokens(content)
            if tokens > 2000:
                # Truncate long messages
                max_chars = 2000 * self.CHARS_PER_TOKEN
                content = content[:max_chars] + "\n[... truncated ...]"
                return {**message, "content": content}
        
        return message
    
    def smart_trim(self, messages: list[dict], target_tokens: int) -> list[dict]:
        """Intelligently trim messages to target token count."""
        current_tokens = self.estimate_messages_tokens(messages)
        
        if current_tokens <= target_tokens:
            return messages
        
        # Strategy: Remove oldest messages first, but keep first and last few
        if len(messages) <= 4:
            return messages
        
        first_msg = messages[0]
        last_msgs = messages[-3:]
        middle_msgs = messages[1:-3]
        
        # Remove from middle until we fit
        while middle_msgs and self.estimate_messages_tokens(
            [first_msg] + middle_msgs + last_msgs
        ) > target_tokens:
            middle_msgs.pop(0)
        
        return [first_msg] + middle_msgs + last_msgs
    
    def extract_key_info(self, messages: list[dict]) -> dict:
        """Extract key information from conversation for memory."""
        key_info = {
            "topics": [],
            "decisions": [],
            "action_items": [],
            "preferences": [],
        }
        
        for msg in messages:
            content = msg.get("content", "")
            if not isinstance(content, str):
                continue
            
            # Extract topics (simple keyword extraction)
            words = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', content)
            key_info["topics"].extend(words[:5])
            
            # Look for decisions
            if any(word in content.lower() for word in ["decided", "will", "going to", "let's"]):
                sentences = content.split(".")
                for s in sentences:
                    if any(word in s.lower() for word in ["decided", "will", "going to"]):
                        key_info["decisions"].append(s.strip()[:100])
            
            # Look for preferences
            if any(word in content.lower() for word in ["prefer", "like", "want", "don't like"]):
                sentences = content.split(".")
                for s in sentences:
                    if any(word in s.lower() for word in ["prefer", "like", "want"]):
                        key_info["preferences"].append(s.strip()[:100])
        
        # Deduplicate
        for key in key_info:
            key_info[key] = list(set(key_info[key]))[:10]
        
        return key_info
