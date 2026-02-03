"""Telegram channel integration."""

import json
import logging
from datetime import datetime
from pathlib import Path

from .base import Channel, ChannelMessage, ChannelType

logger = logging.getLogger(__name__)


class TelegramChannel(Channel):
    """Telegram bot integration using python-telegram-bot."""
    
    channel_type = ChannelType.TELEGRAM
    
    def __init__(self, credentials_dir: Path = None):
        super().__init__(credentials_dir)
        self._bot = None
        self._app = None
        self._token: str | None = None
        self._load_config()
    
    def _load_config(self) -> None:
        """Load Telegram bot token from config."""
        if not self.credentials_dir:
            return
        config_file = self.credentials_dir / "telegram.json"
        if config_file.exists():
            data = json.loads(config_file.read_text())
            self._token = data.get("bot_token")
    
    def configure(self, bot_token: str) -> None:
        """Configure Telegram bot credentials."""
        self._token = bot_token
        if self.credentials_dir:
            self.credentials_dir.mkdir(parents=True, exist_ok=True)
            config_file = self.credentials_dir / "telegram.json"
            config_file.write_text(json.dumps({"bot_token": bot_token}))
    
    async def connect(self) -> bool:
        """Connect to Telegram."""
        if not self._token:
            logger.error("Telegram bot token not configured")
            return False
        
        try:
            from telegram import Bot
            from telegram.ext import Application, MessageHandler, filters
            
            self._bot = Bot(token=self._token)
            self._app = Application.builder().token(self._token).build()
            
            # Add message handler
            async def handle_message(update, context):
                if update.message and update.message.text:
                    msg = ChannelMessage(
                        id=str(update.message.message_id),
                        channel=ChannelType.TELEGRAM,
                        channel_id=str(update.message.chat_id),
                        sender_id=str(update.message.from_user.id),
                        sender_name=update.message.from_user.full_name or "Unknown",
                        content=update.message.text,
                        timestamp=update.message.date.isoformat(),
                        reply_to=str(update.message.reply_to_message.message_id) 
                            if update.message.reply_to_message else None,
                    )
                    self._emit_message(msg)
            
            self._app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
            self._connected = True
            logger.info("Connected to Telegram")
            return True
            
        except ImportError:
            logger.error("python-telegram-bot not installed: pip install python-telegram-bot")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to Telegram: {e}")
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from Telegram."""
        if self._app:
            await self._app.stop()
        self._connected = False
    
    async def send(self, channel_id: str, content: str, reply_to: str = None) -> bool:
        """Send a message to a Telegram chat."""
        if not self._bot:
            return False
        
        try:
            await self._bot.send_message(
                chat_id=int(channel_id),
                text=content,
                reply_to_message_id=int(reply_to) if reply_to else None,
            )
            return True
        except Exception as e:
            logger.error(f"Failed to send Telegram message: {e}")
            return False
    
    async def get_history(self, channel_id: str, limit: int = 50) -> list[ChannelMessage]:
        """Telegram doesn't support fetching history via bot API."""
        return []
    
    async def start_polling(self) -> None:
        """Start polling for messages (blocking)."""
        if self._app:
            await self._app.run_polling()
