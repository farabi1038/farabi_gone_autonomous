"""WhatsApp channel integration via WhatsApp Business API."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from .base import Channel, ChannelMessage, ChannelType

logger = logging.getLogger(__name__)


class WhatsAppChannel(Channel):
    """WhatsApp Business API integration."""
    
    channel_type = ChannelType.WHATSAPP
    
    def __init__(self, credentials_dir: Path = None):
        super().__init__(credentials_dir)
        self._access_token: str | None = None
        self._phone_number_id: str | None = None
        self._webhook_verify_token: str | None = None
        self._load_config()
    
    def _load_config(self) -> None:
        """Load WhatsApp credentials from config."""
        if not self.credentials_dir:
            return
        config_file = self.credentials_dir / "whatsapp.json"
        if config_file.exists():
            data = json.loads(config_file.read_text())
            self._access_token = data.get("access_token")
            self._phone_number_id = data.get("phone_number_id")
            self._webhook_verify_token = data.get("webhook_verify_token")
    
    def configure(self, access_token: str, phone_number_id: str, 
                  webhook_verify_token: str = None) -> None:
        """Configure WhatsApp Business API credentials."""
        self._access_token = access_token
        self._phone_number_id = phone_number_id
        self._webhook_verify_token = webhook_verify_token or "farabi_verify"
        
        if self.credentials_dir:
            self.credentials_dir.mkdir(parents=True, exist_ok=True)
            config_file = self.credentials_dir / "whatsapp.json"
            config_file.write_text(json.dumps({
                "access_token": access_token,
                "phone_number_id": phone_number_id,
                "webhook_verify_token": self._webhook_verify_token,
            }))
    
    async def connect(self) -> bool:
        """Verify WhatsApp API connection."""
        if not self._access_token or not self._phone_number_id:
            logger.error("WhatsApp credentials not configured")
            return False
        
        try:
            import aiohttp
            
            url = f"https://graph.facebook.com/v18.0/{self._phone_number_id}"
            headers = {"Authorization": f"Bearer {self._access_token}"}
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        self._connected = True
                        logger.info("Connected to WhatsApp Business API")
                        return True
                    else:
                        error = await resp.text()
                        logger.error(f"WhatsApp API error: {error}")
                        return False
                        
        except ImportError:
            logger.error("aiohttp not installed")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to WhatsApp: {e}")
            return False
    
    async def disconnect(self) -> None:
        """Disconnect (no persistent connection for WhatsApp)."""
        self._connected = False
    
    async def send(self, channel_id: str, content: str, reply_to: str = None) -> bool:
        """Send a WhatsApp message."""
        if not self._access_token or not self._phone_number_id:
            return False
        
        try:
            import aiohttp
            
            url = f"https://graph.facebook.com/v18.0/{self._phone_number_id}/messages"
            headers = {
                "Authorization": f"Bearer {self._access_token}",
                "Content-Type": "application/json",
            }
            
            payload = {
                "messaging_product": "whatsapp",
                "to": channel_id,
                "type": "text",
                "text": {"body": content},
            }
            
            if reply_to:
                payload["context"] = {"message_id": reply_to}
            
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        return True
                    else:
                        error = await resp.text()
                        logger.error(f"WhatsApp send error: {error}")
                        return False
                        
        except Exception as e:
            logger.error(f"Failed to send WhatsApp message: {e}")
            return False
    
    async def get_history(self, channel_id: str, limit: int = 50) -> list[ChannelMessage]:
        """WhatsApp doesn't support fetching history via API."""
        return []
    
    def parse_webhook(self, payload: dict) -> list[ChannelMessage]:
        """Parse incoming webhook payload from WhatsApp."""
        messages = []
        
        try:
            for entry in payload.get("entry", []):
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    
                    for msg in value.get("messages", []):
                        if msg.get("type") == "text":
                            contact = next(
                                (c for c in value.get("contacts", []) 
                                 if c.get("wa_id") == msg.get("from")),
                                {}
                            )
                            
                            messages.append(ChannelMessage(
                                id=msg.get("id", ""),
                                channel=ChannelType.WHATSAPP,
                                channel_id=msg.get("from", ""),
                                sender_id=msg.get("from", ""),
                                sender_name=contact.get("profile", {}).get("name", "Unknown"),
                                content=msg.get("text", {}).get("body", ""),
                                timestamp=datetime.fromtimestamp(
                                    int(msg.get("timestamp", 0))
                                ).isoformat(),
                                reply_to=msg.get("context", {}).get("id"),
                            ))
        except Exception as e:
            logger.error(f"Failed to parse WhatsApp webhook: {e}")
        
        return messages
    
    def verify_webhook(self, mode: str, token: str, challenge: str) -> str | None:
        """Verify WhatsApp webhook subscription."""
        if mode == "subscribe" and token == self._webhook_verify_token:
            return challenge
        return None
