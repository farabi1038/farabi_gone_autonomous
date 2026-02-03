"""Multi-channel messaging support for Farabi."""

from .base import Channel, ChannelMessage, ChannelType
from .telegram import TelegramChannel
from .discord import DiscordChannel
from .whatsapp import WhatsAppChannel
from .router import ChannelRouter

__all__ = [
    "Channel", "ChannelMessage", "ChannelType",
    "TelegramChannel", "DiscordChannel", "WhatsAppChannel",
    "ChannelRouter",
]
