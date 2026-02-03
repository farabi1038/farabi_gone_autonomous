"""Channel router for unified message handling across platforms."""

import asyncio
import logging
from datetime import datetime
from pathlib import Path
from typing import Callable

from .base import Channel, ChannelMessage, ChannelType
from .telegram import TelegramChannel
from .discord import DiscordChannel
from .whatsapp import WhatsAppChannel

logger = logging.getLogger(__name__)


class ChannelRouter:
    """Routes messages between multiple channels and the agent."""
    
    CHANNEL_CLASSES = {
        ChannelType.TELEGRAM: TelegramChannel,
        ChannelType.DISCORD: DiscordChannel,
        ChannelType.WHATSAPP: WhatsAppChannel,
    }
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self._channels: dict[ChannelType, Channel] = {}
        self._message_handler: Callable[[ChannelMessage], str] | None = None
        self._message_log: list[ChannelMessage] = []
    
    def on_message(self, handler: Callable[[ChannelMessage], str]) -> None:
        """Set the message handler that processes incoming messages."""
        self._message_handler = handler
    
    async def add_channel(self, channel_type: ChannelType) -> bool:
        """Add and connect a channel."""
        if channel_type in self._channels:
            return True
        
        channel_class = self.CHANNEL_CLASSES.get(channel_type)
        if not channel_class:
            logger.error(f"Unknown channel type: {channel_type}")
            return False
        
        channel = channel_class(self.credentials_dir)
        channel.on_message(self._handle_incoming)
        
        if await channel.connect():
            self._channels[channel_type] = channel
            logger.info(f"Added channel: {channel_type.value}")
            return True
        return False
    
    async def remove_channel(self, channel_type: ChannelType) -> None:
        """Remove and disconnect a channel."""
        if channel_type in self._channels:
            await self._channels[channel_type].disconnect()
            del self._channels[channel_type]
            logger.info(f"Removed channel: {channel_type.value}")
    
    def _handle_incoming(self, message: ChannelMessage) -> None:
        """Handle an incoming message from any channel."""
        self._message_log.append(message)
        logger.info(f"[{message.channel.value}] {message.sender_name}: {message.content[:50]}...")
        
        if self._message_handler:
            asyncio.create_task(self._process_and_respond(message))
    
    async def _process_and_respond(self, message: ChannelMessage) -> None:
        """Process message and send response."""
        try:
            response = self._message_handler(message)
            if response:
                await self.send(
                    message.channel,
                    message.channel_id,
                    response,
                    reply_to=message.id,
                )
        except Exception as e:
            logger.error(f"Error processing message: {e}")
    
    async def send(self, channel_type: ChannelType, channel_id: str, 
                   content: str, reply_to: str = None) -> bool:
        """Send a message to a specific channel."""
        channel = self._channels.get(channel_type)
        if not channel:
            logger.error(f"Channel not connected: {channel_type.value}")
            return False
        
        return await channel.send(channel_id, content, reply_to)
    
    async def broadcast(self, content: str, channel_ids: dict[ChannelType, str]) -> dict:
        """Broadcast a message to multiple channels."""
        results = {}
        for channel_type, channel_id in channel_ids.items():
            results[channel_type.value] = await self.send(channel_type, channel_id, content)
        return results
    
    def get_connected_channels(self) -> list[ChannelType]:
        """Get list of connected channels."""
        return [ct for ct, ch in self._channels.items() if ch.is_connected]
    
    def get_message_log(self, limit: int = 100) -> list[dict]:
        """Get recent message log."""
        return [m.to_dict() for m in self._message_log[-limit:]]
    
    def get_channel_status(self) -> dict:
        """Get status of all channels."""
        status = {}
        for channel_type in ChannelType:
            if channel_type in self._channels:
                status[channel_type.value] = {
                    "connected": self._channels[channel_type].is_connected,
                    "configured": True,
                }
            else:
                status[channel_type.value] = {
                    "connected": False,
                    "configured": False,
                }
        return status
    
    async def start_all(self) -> None:
        """Start all connected channels (for polling-based channels)."""
        tasks = []
        for channel_type, channel in self._channels.items():
            if hasattr(channel, 'start_polling'):
                tasks.append(channel.start_polling())
            elif hasattr(channel, 'start'):
                tasks.append(channel.start())
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def stop_all(self) -> None:
        """Stop and disconnect all channels."""
        for channel_type in list(self._channels.keys()):
            await self.remove_channel(channel_type)
