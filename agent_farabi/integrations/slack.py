"""Slack integration for messaging and channel management."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

try:
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
    from slack_sdk.socket_mode import SocketModeClient
    from slack_sdk.socket_mode.request import SocketModeRequest
    from slack_sdk.socket_mode.response import SocketModeResponse
    SLACK_AVAILABLE = True
except ImportError:
    SLACK_AVAILABLE = False
    logger.warning("Slack SDK not installed. Run: pip install slack-sdk")


class SlackIntegration:
    """Slack integration using Slack SDK."""
    
    def __init__(self, credentials_dir: Path):
        if not SLACK_AVAILABLE:
            raise ImportError("Slack SDK required. Install with: pip install slack-sdk")
        self.credentials_dir = credentials_dir
        self.credentials_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = credentials_dir / "slack_config.json"
        self._client = None
        self._socket_client = None
    
    def is_configured(self) -> bool:
        return self.config_path.exists()
    
    def configure(self, bot_token: str, app_token: str | None = None, signing_secret: str | None = None) -> None:
        config = {"bot_token": bot_token, "app_token": app_token, "signing_secret": signing_secret}
        self.config_path.write_text(json.dumps(config))
        logger.info("Slack credentials saved")
    
    def _load_config(self) -> dict:
        if not self.config_path.exists():
            raise FileNotFoundError("Slack not configured. Create a Slack app and call configure().")
        return json.loads(self.config_path.read_text())
    
    @property
    def client(self) -> WebClient:
        if not self._client:
            config = self._load_config()
            self._client = WebClient(token=config["bot_token"])
        return self._client
    
    def test_connection(self) -> dict:
        try:
            response = self.client.auth_test()
            return {"ok": True, "bot_id": response["bot_id"], "user": response["user"], "team": response["team"]}
        except SlackApiError as e:
            return {"ok": False, "error": str(e)}
    
    def list_channels(self, include_private: bool = False) -> list[dict]:
        types = "public_channel,private_channel" if include_private else "public_channel"
        channels = []
        cursor = None
        while True:
            response = self.client.conversations_list(types=types, cursor=cursor, limit=200)
            for channel in response["channels"]:
                channels.append({
                    "id": channel["id"], "name": channel["name"],
                    "is_private": channel.get("is_private", False),
                    "is_member": channel.get("is_member", False),
                    "topic": channel.get("topic", {}).get("value"),
                    "purpose": channel.get("purpose", {}).get("value"),
                })
            cursor = response.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        return channels
    
    def get_channel_info(self, channel_id: str) -> dict:
        response = self.client.conversations_info(channel=channel_id)
        channel = response["channel"]
        return {
            "id": channel["id"], "name": channel["name"],
            "is_private": channel.get("is_private", False),
            "topic": channel.get("topic", {}).get("value"),
            "purpose": channel.get("purpose", {}).get("value"),
            "num_members": channel.get("num_members"),
            "created": datetime.fromtimestamp(channel["created"]).isoformat(),
        }
    
    def send_message(self, channel: str, text: str, thread_ts: str | None = None,
                     blocks: list[dict] | None = None) -> dict:
        kwargs: dict[str, Any] = {"channel": channel, "text": text}
        if thread_ts:
            kwargs["thread_ts"] = thread_ts
        if blocks:
            kwargs["blocks"] = blocks
        response = self.client.chat_postMessage(**kwargs)
        return {"ok": True, "ts": response["ts"], "channel": response["channel"]}
    
    def send_dm(self, user_id: str, text: str) -> dict:
        response = self.client.conversations_open(users=[user_id])
        channel_id = response["channel"]["id"]
        return self.send_message(channel_id, text)
    
    def get_messages(self, channel: str, limit: int = 100, oldest: str | None = None,
                     latest: str | None = None) -> list[dict]:
        kwargs: dict[str, Any] = {"channel": channel, "limit": limit}
        if oldest:
            kwargs["oldest"] = oldest
        if latest:
            kwargs["latest"] = latest
        response = self.client.conversations_history(**kwargs)
        return [{"ts": msg["ts"], "user": msg.get("user"), "text": msg.get("text"),
                 "type": msg.get("type"), "thread_ts": msg.get("thread_ts"),
                 "reply_count": msg.get("reply_count", 0)} for msg in response["messages"]]
    
    def get_thread_replies(self, channel: str, thread_ts: str) -> list[dict]:
        response = self.client.conversations_replies(channel=channel, ts=thread_ts)
        return [{"ts": msg["ts"], "user": msg.get("user"), "text": msg.get("text")}
                for msg in response["messages"]]
    
    def list_users(self) -> list[dict]:
        users = []
        cursor = None
        while True:
            response = self.client.users_list(cursor=cursor, limit=200)
            for user in response["members"]:
                if not user.get("is_bot") and not user.get("deleted"):
                    users.append({
                        "id": user["id"], "name": user.get("name"),
                        "real_name": user.get("real_name"),
                        "email": user.get("profile", {}).get("email"),
                        "is_admin": user.get("is_admin", False),
                    })
            cursor = response.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        return users
    
    def get_user_info(self, user_id: str) -> dict:
        response = self.client.users_info(user=user_id)
        user = response["user"]
        return {
            "id": user["id"], "name": user.get("name"), "real_name": user.get("real_name"),
            "email": user.get("profile", {}).get("email"), "title": user.get("profile", {}).get("title"),
            "status_text": user.get("profile", {}).get("status_text"), "is_admin": user.get("is_admin", False),
        }
    
    def search_messages(self, query: str, count: int = 20) -> list[dict]:
        response = self.client.search_messages(query=query, count=count)
        return [{"ts": match["ts"], "text": match.get("text"), "user": match.get("user"),
                 "channel": match.get("channel", {}).get("name"), "permalink": match.get("permalink")}
                for match in response.get("messages", {}).get("matches", [])]
    
    def start_socket_mode(self, message_handler: Callable[[dict], str | None]) -> None:
        config = self._load_config()
        if not config.get("app_token"):
            raise ValueError("App token required for Socket Mode. Configure with app_token.")
        self._socket_client = SocketModeClient(app_token=config["app_token"], web_client=self.client)
        
        def process_event(client: SocketModeClient, req: SocketModeRequest):
            if req.type == "events_api":
                event = req.payload.get("event", {})
                if event.get("type") == "message" and not event.get("bot_id"):
                    response_text = message_handler(event)
                    if response_text:
                        self.send_message(channel=event["channel"], text=response_text,
                                          thread_ts=event.get("thread_ts") or event.get("ts"))
                client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
        
        self._socket_client.socket_mode_request_listeners.append(process_event)
        self._socket_client.connect()
        logger.info("Slack Socket Mode connected")
    
    def stop_socket_mode(self) -> None:
        if self._socket_client:
            self._socket_client.close()
            self._socket_client = None
