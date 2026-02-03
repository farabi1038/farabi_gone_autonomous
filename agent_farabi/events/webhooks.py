"""Webhook server for receiving external events."""

import asyncio
import hashlib
import hmac
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Coroutine
import uuid

logger = logging.getLogger(__name__)


@dataclass
class WebhookConfig:
    """Configuration for a webhook endpoint."""
    id: str
    name: str
    path: str  # URL path like /webhooks/github
    secret: str = ""  # For signature verification
    source_type: str = "custom"  # github, gitlab, slack, stripe, custom
    enabled: bool = True
    action: str = ""  # Agent action to trigger
    filter: dict = field(default_factory=dict)  # Filter conditions
    created_at: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat()


@dataclass
class WebhookEvent:
    """A received webhook event."""
    id: str
    webhook_id: str
    source: str
    payload: dict
    headers: dict
    timestamp: str
    verified: bool = False
    processed: bool = False


WebhookHandler = Callable[[WebhookEvent], Coroutine[Any, Any, dict]]


class WebhookServer:
    """HTTP server for receiving webhooks."""
    
    def __init__(self, workspace_dir: Path, host: str = "127.0.0.1", port: int = 8765):
        self.workspace_dir = workspace_dir
        self.host = host
        self.port = port
        self.config_file = workspace_dir / "webhooks" / "config.json"
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        
        self._webhooks: dict[str, WebhookConfig] = {}
        self._handlers: dict[str, WebhookHandler] = {}
        self._event_log: list[WebhookEvent] = []
        self._server = None
        self._running = False
        self._action_handler: Callable[[str, dict], Any] = None
        
        self._load_config()
    
    def _load_config(self) -> None:
        """Load webhook configurations."""
        if self.config_file.exists():
            try:
                data = json.loads(self.config_file.read_text())
                for wh_data in data.get("webhooks", []):
                    wh = WebhookConfig(**wh_data)
                    self._webhooks[wh.id] = wh
            except Exception as e:
                logger.error(f"Failed to load webhook config: {e}")
    
    def _save_config(self) -> None:
        """Save webhook configurations."""
        data = {
            "webhooks": [
                {k: v for k, v in wh.__dict__.items()}
                for wh in self._webhooks.values()
            ]
        }
        self.config_file.write_text(json.dumps(data, indent=2))
    
    def on_action(self, handler: Callable[[str, dict], Any]) -> None:
        """Set the handler for webhook-triggered actions."""
        self._action_handler = handler
    
    def register_webhook(self, name: str, path: str, source_type: str = "custom",
                         secret: str = "", action: str = "", 
                         filter: dict = None) -> WebhookConfig:
        """Register a new webhook endpoint."""
        webhook = WebhookConfig(
            id="",
            name=name,
            path=path,
            source_type=source_type,
            secret=secret,
            action=action,
            filter=filter or {},
        )
        self._webhooks[webhook.id] = webhook
        self._save_config()
        logger.info(f"Registered webhook: {name} at {path}")
        return webhook
    
    def unregister_webhook(self, webhook_id: str) -> bool:
        """Unregister a webhook."""
        if webhook_id in self._webhooks:
            del self._webhooks[webhook_id]
            self._save_config()
            return True
        return False
    
    def list_webhooks(self) -> list[dict]:
        """List all registered webhooks."""
        return [wh.__dict__ for wh in self._webhooks.values()]
    
    def get_webhook_by_path(self, path: str) -> WebhookConfig | None:
        """Get webhook config by path."""
        for wh in self._webhooks.values():
            if wh.path == path:
                return wh
        return None
    
    def _verify_signature(self, webhook: WebhookConfig, payload: bytes, 
                          headers: dict) -> bool:
        """Verify webhook signature."""
        if not webhook.secret:
            return True
        
        if webhook.source_type == "github":
            signature = headers.get("X-Hub-Signature-256", "")
            if signature.startswith("sha256="):
                expected = hmac.new(
                    webhook.secret.encode(),
                    payload,
                    hashlib.sha256
                ).hexdigest()
                return hmac.compare_digest(signature[7:], expected)
        
        elif webhook.source_type == "gitlab":
            token = headers.get("X-Gitlab-Token", "")
            return hmac.compare_digest(token, webhook.secret)
        
        elif webhook.source_type == "slack":
            timestamp = headers.get("X-Slack-Request-Timestamp", "")
            signature = headers.get("X-Slack-Signature", "")
            sig_basestring = f"v0:{timestamp}:{payload.decode()}"
            expected = "v0=" + hmac.new(
                webhook.secret.encode(),
                sig_basestring.encode(),
                hashlib.sha256
            ).hexdigest()
            return hmac.compare_digest(signature, expected)
        
        elif webhook.source_type == "stripe":
            signature = headers.get("Stripe-Signature", "")
            # Simplified Stripe verification
            return bool(signature)
        
        # Custom: check X-Webhook-Secret header
        return headers.get("X-Webhook-Secret", "") == webhook.secret
    
    def _matches_filter(self, webhook: WebhookConfig, payload: dict) -> bool:
        """Check if payload matches webhook filter."""
        if not webhook.filter:
            return True
        
        for key, expected in webhook.filter.items():
            # Support nested keys like "action.type"
            value = payload
            for part in key.split("."):
                if isinstance(value, dict):
                    value = value.get(part)
                else:
                    value = None
                    break
            
            if isinstance(expected, list):
                if value not in expected:
                    return False
            elif value != expected:
                return False
        
        return True
    
    async def _handle_request(self, reader: asyncio.StreamReader, 
                              writer: asyncio.StreamWriter) -> None:
        """Handle incoming HTTP request."""
        try:
            # Read request line
            request_line = await reader.readline()
            method, path, _ = request_line.decode().strip().split(" ", 2)
            
            # Read headers
            headers = {}
            while True:
                line = await reader.readline()
                if line == b"\r\n":
                    break
                if b":" in line:
                    key, value = line.decode().strip().split(":", 1)
                    headers[key.strip()] = value.strip()
            
            # Read body
            content_length = int(headers.get("Content-Length", 0))
            body = await reader.read(content_length) if content_length else b""
            
            # Process webhook
            response = await self._process_webhook(method, path, headers, body)
            
            # Send response
            status = response.get("status", 200)
            body_json = json.dumps(response.get("body", {}))
            http_response = (
                f"HTTP/1.1 {status} OK\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(body_json)}\r\n"
                f"\r\n"
                f"{body_json}"
            )
            writer.write(http_response.encode())
            await writer.drain()
            
        except Exception as e:
            logger.error(f"Webhook request error: {e}")
        finally:
            writer.close()
            await writer.wait_closed()
    
    async def _process_webhook(self, method: str, path: str, 
                               headers: dict, body: bytes) -> dict:
        """Process a webhook request."""
        # Health check
        if path == "/health":
            return {"status": 200, "body": {"status": "ok"}}
        
        # Find matching webhook
        webhook = self.get_webhook_by_path(path)
        if not webhook:
            return {"status": 404, "body": {"error": "Webhook not found"}}
        
        if not webhook.enabled:
            return {"status": 503, "body": {"error": "Webhook disabled"}}
        
        # Parse payload
        try:
            payload = json.loads(body) if body else {}
        except json.JSONDecodeError:
            payload = {"raw": body.decode()}
        
        # Verify signature
        verified = self._verify_signature(webhook, body, headers)
        if webhook.secret and not verified:
            logger.warning(f"Webhook signature verification failed: {webhook.name}")
            return {"status": 401, "body": {"error": "Invalid signature"}}
        
        # Check filter
        if not self._matches_filter(webhook, payload):
            return {"status": 200, "body": {"status": "filtered"}}
        
        # Create event
        event = WebhookEvent(
            id=str(uuid.uuid4())[:12],
            webhook_id=webhook.id,
            source=webhook.source_type,
            payload=payload,
            headers=headers,
            timestamp=datetime.utcnow().isoformat(),
            verified=verified,
        )
        self._event_log.append(event)
        
        # Execute action
        if webhook.action and self._action_handler:
            try:
                await asyncio.to_thread(
                    self._action_handler, 
                    webhook.action, 
                    {"event": event.__dict__, "payload": payload}
                )
                event.processed = True
            except Exception as e:
                logger.error(f"Webhook action failed: {e}")
                return {"status": 500, "body": {"error": str(e)}}
        
        # Call custom handler if registered
        if webhook.id in self._handlers:
            try:
                result = await self._handlers[webhook.id](event)
                return {"status": 200, "body": result}
            except Exception as e:
                logger.error(f"Webhook handler error: {e}")
                return {"status": 500, "body": {"error": str(e)}}
        
        return {"status": 200, "body": {"status": "received", "event_id": event.id}}
    
    def register_handler(self, webhook_id: str, handler: WebhookHandler) -> None:
        """Register a custom handler for a webhook."""
        self._handlers[webhook_id] = handler
    
    async def start(self) -> None:
        """Start the webhook server."""
        self._server = await asyncio.start_server(
            self._handle_request,
            self.host,
            self.port,
        )
        self._running = True
        logger.info(f"Webhook server started at http://{self.host}:{self.port}")
        
        async with self._server:
            await self._server.serve_forever()
    
    def stop(self) -> None:
        """Stop the webhook server."""
        if self._server:
            self._server.close()
        self._running = False
    
    def get_event_log(self, webhook_id: str = None, limit: int = 100) -> list[dict]:
        """Get recent webhook events."""
        events = self._event_log
        if webhook_id:
            events = [e for e in events if e.webhook_id == webhook_id]
        return [e.__dict__ for e in events[-limit:]]
    
    def get_webhook_url(self, webhook_id: str) -> str | None:
        """Get the full URL for a webhook."""
        webhook = self._webhooks.get(webhook_id)
        if webhook:
            return f"http://{self.host}:{self.port}{webhook.path}"
        return None


class WebhookHandler:
    """Decorator for webhook handlers."""
    
    _handlers: dict[str, Callable] = {}
    
    @classmethod
    def register(cls, source_type: str):
        """Decorator to register a webhook handler."""
        def decorator(func):
            cls._handlers[source_type] = func
            return func
        return decorator
    
    @classmethod
    def get_handler(cls, source_type: str) -> Callable | None:
        """Get handler for a source type."""
        return cls._handlers.get(source_type)


# Pre-built handlers for common webhook sources
@WebhookHandler.register("github")
async def handle_github_webhook(event: WebhookEvent) -> dict:
    """Handle GitHub webhook events."""
    payload = event.payload
    action = payload.get("action", "")
    
    # Determine event type
    if "pull_request" in payload:
        event_type = f"pull_request.{action}"
        pr = payload["pull_request"]
        return {
            "event_type": event_type,
            "title": pr.get("title"),
            "number": pr.get("number"),
            "user": pr.get("user", {}).get("login"),
            "url": pr.get("html_url"),
        }
    
    elif "issue" in payload:
        event_type = f"issue.{action}"
        issue = payload["issue"]
        return {
            "event_type": event_type,
            "title": issue.get("title"),
            "number": issue.get("number"),
            "user": issue.get("user", {}).get("login"),
            "url": issue.get("html_url"),
        }
    
    elif "commits" in payload:
        return {
            "event_type": "push",
            "ref": payload.get("ref"),
            "commits": len(payload.get("commits", [])),
            "pusher": payload.get("pusher", {}).get("name"),
        }
    
    return {"event_type": "unknown", "payload": payload}


@WebhookHandler.register("slack")
async def handle_slack_webhook(event: WebhookEvent) -> dict:
    """Handle Slack webhook events."""
    payload = event.payload
    
    # URL verification challenge
    if payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge")}
    
    # Event callback
    if payload.get("type") == "event_callback":
        slack_event = payload.get("event", {})
        return {
            "event_type": slack_event.get("type"),
            "user": slack_event.get("user"),
            "channel": slack_event.get("channel"),
            "text": slack_event.get("text"),
        }
    
    return {"event_type": payload.get("type", "unknown")}


@WebhookHandler.register("stripe")
async def handle_stripe_webhook(event: WebhookEvent) -> dict:
    """Handle Stripe webhook events."""
    payload = event.payload
    event_type = payload.get("type", "")
    data = payload.get("data", {}).get("object", {})
    
    return {
        "event_type": event_type,
        "object_id": data.get("id"),
        "amount": data.get("amount"),
        "currency": data.get("currency"),
        "status": data.get("status"),
    }
