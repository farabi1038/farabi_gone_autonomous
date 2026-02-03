"""Enhanced Slack tools for workspace management."""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class SlackMessage:
    """A Slack message."""
    ts: str
    channel: str
    user: str
    user_name: str
    text: str
    thread_ts: str | None = None
    reactions: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    is_bot: bool = False


@dataclass
class SlackChannel:
    """A Slack channel."""
    id: str
    name: str
    is_private: bool
    is_member: bool
    topic: str = ""
    purpose: str = ""
    member_count: int = 0


@dataclass
class SlackUser:
    """A Slack user."""
    id: str
    name: str
    real_name: str
    email: str | None = None
    is_bot: bool = False
    status: str = ""


class SlackTools:
    """Enhanced Slack workspace tools."""
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self._client = None
        self._users_cache: dict[str, SlackUser] = {}
    
    def _get_client(self):
        """Get Slack client."""
        if self._client is None:
            from ..integrations.slack import SlackIntegration
            integration = SlackIntegration(self.credentials_dir)
            self._client = integration.client
        return self._client
    
    async def list_channels(self, include_private: bool = False) -> list[SlackChannel]:
        """List all channels."""
        client = self._get_client()
        if not client:
            return []
        
        try:
            channels = []
            cursor = None
            
            while True:
                result = client.conversations_list(
                    types="public_channel,private_channel" if include_private else "public_channel",
                    cursor=cursor,
                    limit=200,
                )
                
                for ch in result.get("channels", []):
                    channels.append(SlackChannel(
                        id=ch["id"],
                        name=ch["name"],
                        is_private=ch.get("is_private", False),
                        is_member=ch.get("is_member", False),
                        topic=ch.get("topic", {}).get("value", ""),
                        purpose=ch.get("purpose", {}).get("value", ""),
                        member_count=ch.get("num_members", 0),
                    ))
                
                cursor = result.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break
            
            return channels
        except Exception as e:
            logger.error(f"Failed to list channels: {e}")
            return []
    
    async def get_channel_history(self, channel: str, limit: int = 50) -> list[SlackMessage]:
        """Get message history from a channel."""
        client = self._get_client()
        if not client:
            return []
        
        try:
            result = client.conversations_history(channel=channel, limit=limit)
            messages = []
            
            for msg in result.get("messages", []):
                user_id = msg.get("user", "")
                user_name = await self._get_user_name(user_id)
                
                messages.append(SlackMessage(
                    ts=msg["ts"],
                    channel=channel,
                    user=user_id,
                    user_name=user_name,
                    text=msg.get("text", ""),
                    thread_ts=msg.get("thread_ts"),
                    reactions=msg.get("reactions", []),
                    attachments=msg.get("attachments", []),
                    is_bot=msg.get("bot_id") is not None,
                ))
            
            return messages
        except Exception as e:
            logger.error(f"Failed to get channel history: {e}")
            return []

    async def _get_user_name(self, user_id: str) -> str:
        """Get user name from cache or API."""
        if not user_id:
            return "Unknown"
        
        if user_id in self._users_cache:
            return self._users_cache[user_id].real_name
        
        client = self._get_client()
        if client:
            try:
                result = client.users_info(user=user_id)
                user = result.get("user", {})
                self._users_cache[user_id] = SlackUser(
                    id=user_id,
                    name=user.get("name", ""),
                    real_name=user.get("real_name", user.get("name", "")),
                    email=user.get("profile", {}).get("email"),
                    is_bot=user.get("is_bot", False),
                )
                return self._users_cache[user_id].real_name
            except Exception:
                pass
        
        return user_id
    
    async def send_message(self, channel: str, text: str,
                           thread_ts: str = None) -> str | None:
        """Send a message to a channel."""
        client = self._get_client()
        if not client:
            return None
        
        try:
            result = client.chat_postMessage(
                channel=channel,
                text=text,
                thread_ts=thread_ts,
            )
            return result.get("ts")
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return None
    
    async def reply_in_thread(self, channel: str, thread_ts: str, text: str) -> str | None:
        """Reply in a thread."""
        return await self.send_message(channel, text, thread_ts=thread_ts)
    
    async def add_reaction(self, channel: str, timestamp: str, emoji: str) -> bool:
        """Add a reaction to a message."""
        client = self._get_client()
        if not client:
            return False
        
        try:
            client.reactions_add(channel=channel, timestamp=timestamp, name=emoji)
            return True
        except Exception as e:
            logger.error(f"Failed to add reaction: {e}")
            return False
    
    async def search_messages(self, query: str, limit: int = 20) -> list[SlackMessage]:
        """Search messages in workspace."""
        client = self._get_client()
        if not client:
            return []
        
        try:
            result = client.search_messages(query=query, count=limit)
            messages = []
            
            for match in result.get("messages", {}).get("matches", []):
                messages.append(SlackMessage(
                    ts=match["ts"],
                    channel=match.get("channel", {}).get("id", ""),
                    user=match.get("user", ""),
                    user_name=match.get("username", ""),
                    text=match.get("text", ""),
                ))
            
            return messages
        except Exception as e:
            logger.error(f"Failed to search messages: {e}")
            return []
    
    async def list_users(self) -> list[SlackUser]:
        """List all users in workspace."""
        client = self._get_client()
        if not client:
            return []
        
        try:
            result = client.users_list()
            users = []
            
            for user in result.get("members", []):
                if not user.get("deleted"):
                    users.append(SlackUser(
                        id=user["id"],
                        name=user.get("name", ""),
                        real_name=user.get("real_name", ""),
                        email=user.get("profile", {}).get("email"),
                        is_bot=user.get("is_bot", False),
                        status=user.get("profile", {}).get("status_text", ""),
                    ))
            
            return users
        except Exception as e:
            logger.error(f"Failed to list users: {e}")
            return []
    
    async def get_user_presence(self, user_id: str) -> str:
        """Get user's presence status."""
        client = self._get_client()
        if not client:
            return "unknown"
        
        try:
            result = client.users_getPresence(user=user_id)
            return result.get("presence", "unknown")
        except Exception:
            return "unknown"
    
    async def set_status(self, text: str, emoji: str = None,
                         expiration: int = None) -> bool:
        """Set user status."""
        client = self._get_client()
        if not client:
            return False
        
        try:
            profile = {"status_text": text}
            if emoji:
                profile["status_emoji"] = emoji
            if expiration:
                profile["status_expiration"] = expiration
            
            client.users_profile_set(profile=profile)
            return True
        except Exception as e:
            logger.error(f"Failed to set status: {e}")
            return False
    
    async def create_channel(self, name: str, is_private: bool = False) -> SlackChannel | None:
        """Create a new channel."""
        client = self._get_client()
        if not client:
            return None
        
        try:
            result = client.conversations_create(name=name, is_private=is_private)
            ch = result.get("channel", {})
            return SlackChannel(
                id=ch["id"],
                name=ch["name"],
                is_private=is_private,
                is_member=True,
            )
        except Exception as e:
            logger.error(f"Failed to create channel: {e}")
            return None
    
    async def invite_to_channel(self, channel: str, users: list[str]) -> bool:
        """Invite users to a channel."""
        client = self._get_client()
        if not client:
            return False
        
        try:
            client.conversations_invite(channel=channel, users=",".join(users))
            return True
        except Exception as e:
            logger.error(f"Failed to invite users: {e}")
            return False
    
    def summarize_channel(self, messages: list[SlackMessage]) -> dict:
        """Generate a summary of channel activity."""
        total = len(messages)
        
        # Group by user
        by_user = {}
        for msg in messages:
            by_user[msg.user_name] = by_user.get(msg.user_name, 0) + 1
        
        top_contributors = sorted(by_user.items(), key=lambda x: x[1], reverse=True)[:5]
        
        # Count threads
        threads = len(set(m.thread_ts for m in messages if m.thread_ts))
        
        return {
            "total_messages": total,
            "unique_users": len(by_user),
            "threads": threads,
            "top_contributors": [{"name": c[0], "count": c[1]} for c in top_contributors],
            "recent": [{"user": m.user_name, "text": m.text[:100]} for m in messages[:5]],
        }
