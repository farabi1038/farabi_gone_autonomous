"""Discord channel integration."""

import json
import logging
from datetime import datetime
from pathlib import Path

from .base import Channel, ChannelMessage, ChannelType

logger = logging.getLogger(__name__)


class DiscordChannel(Channel):
    """Discord bot integration using discord.py."""
    
    channel_type = ChannelType.DISCORD
    
    def __init__(self, credentials_dir: Path = None):
        super().__init__(credentials_dir)
        self._client = None
        self._token: str | None = None
        self._load_config()
    
    def _load_config(self) -> None:
        """Load Discord bot token from config."""
        if not self.credentials_dir:
            return
        config_file = self.credentials_dir / "discord.json"
        if config_file.exists():
            data = json.loads(config_file.read_text())
            self._token = data.get("bot_token")
    
    def configure(self, bot_token: str) -> None:
        """Configure Discord bot credentials."""
        self._token = bot_token
        if self.credentials_dir:
            self.credentials_dir.mkdir(parents=True, exist_ok=True)
            config_file = self.credentials_dir / "discord.json"
            config_file.write_text(json.dumps({"bot_token": bot_token}))
    
    async def connect(self) -> bool:
        """Connect to Discord."""
        if not self._token:
            logger.error("Discord bot token not configured")
            return False
        
        try:
            import discord
            
            intents = discord.Intents.default()
            intents.message_content = True
            
            self._client = discord.Client(intents=intents)
            
            @self._client.event
            async def on_message(message):
                if message.author == self._client.user:
                    return
                
                msg = ChannelMessage(
                    id=str(message.id),
                    channel=ChannelType.DISCORD,
                    channel_id=str(message.channel.id),
                    sender_id=str(message.author.id),
                    sender_name=message.author.display_name,
                    content=message.content,
                    timestamp=message.created_at.isoformat(),
                    reply_to=str(message.reference.message_id) if message.reference else None,
                    attachments=[{"url": a.url, "filename": a.filename} for a in message.attachments],
                )
                self._emit_message(msg)
            
            @self._client.event
            async def on_ready():
                logger.info(f"Discord connected as {self._client.user}")
                self._connected = True
            
            return True
            
        except ImportError:
            logger.error("discord.py not installed: pip install discord.py")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to Discord: {e}")
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from Discord."""
        if self._client:
            await self._client.close()
        self._connected = False
    
    async def send(self, channel_id: str, content: str, reply_to: str = None) -> bool:
        """Send a message to a Discord channel."""
        if not self._client:
            return False
        
        try:
            channel = self._client.get_channel(int(channel_id))
            if not channel:
                channel = await self._client.fetch_channel(int(channel_id))
            
            if reply_to:
                ref_msg = await channel.fetch_message(int(reply_to))
                await ref_msg.reply(content)
            else:
                await channel.send(content)
            return True
        except Exception as e:
            logger.error(f"Failed to send Discord message: {e}")
            return False
    
    async def get_history(self, channel_id: str, limit: int = 50) -> list[ChannelMessage]:
        """Get message history from a Discord channel."""
        if not self._client:
            return []
        
        try:
            channel = self._client.get_channel(int(channel_id))
            if not channel:
                channel = await self._client.fetch_channel(int(channel_id))
            
            messages = []
            async for msg in channel.history(limit=limit):
                messages.append(ChannelMessage(
                    id=str(msg.id),
                    channel=ChannelType.DISCORD,
                    channel_id=str(msg.channel.id),
                    sender_id=str(msg.author.id),
                    sender_name=msg.author.display_name,
                    content=msg.content,
                    timestamp=msg.created_at.isoformat(),
                ))
            return messages
        except Exception as e:
            logger.error(f"Failed to get Discord history: {e}")
            return []
    
    async def start(self) -> None:
        """Start the Discord client (blocking)."""
        if self._client and self._token:
            await self._client.start(self._token)
