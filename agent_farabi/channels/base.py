"""Base channel interface for multi-platform messaging."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger(__name__)


class ChannelType(str, Enum):
    """Supported messaging channels."""
    TELEGRAM = "telegram"
    DISCORD = "discord"
    WHATSAPP = "whatsapp"
    SLACK = "slack"
    CLI = "cli"
    WEB = "web"
    API = "api"


@dataclass
class ChannelMessage:
    """A message from any channel."""
    id: str
    channel: ChannelType
    channel_id: str  # Chat/channel/room ID
    sender_id: str
    sender_name: str
    content: str
    timestamp: str
    reply_to: str | None = None
    attachments: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "channel": self.channel.value,
            "channel_id": self.channel_id,
            "sender_id": self.sender_id,
            "sender_name": self.sender_name,
            "content": self.content,
            "timestamp": self.timestamp,
            "reply_to": self.reply_to,
            "attachments": self.attachments,
            "metadata": self.metadata,
        }


class Channel(ABC):
    """Abstract base class for messaging channels."""
    
    channel_type: ChannelType
    
    def __init__(self, credentials_dir=None):
        self.credentials_dir = credentials_dir
        self._connected = False
        self._on_message: Callable[[ChannelMessage], None] | None = None
    
    @property
    def is_connected(self) -> bool:
        return self._connected
    
    def on_message(self, callback: Callable[[ChannelMessage], None]) -> None:
        """Register a callback for incoming messages."""
        self._on_message = callback
    
    @abstractmethod
    async def connect(self) -> bool:
        """Connect to the channel."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the channel."""
        pass
    
    @abstractmethod
    async def send(self, channel_id: str, content: str, reply_to: str = None) -> bool:
        """Send a message to a channel."""
        pass
    
    @abstractmethod
    async def get_history(self, channel_id: str, limit: int = 50) -> list[ChannelMessage]:
        """Get message history from a channel."""
        pass
    
    def _emit_message(self, message: ChannelMessage) -> None:
        """Emit a received message to the callback."""
        if self._on_message:
            self._on_message(message)
