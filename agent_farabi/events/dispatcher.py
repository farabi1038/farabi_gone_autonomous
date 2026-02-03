"""Event dispatcher for event-driven automation."""

import asyncio
import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Coroutine
import uuid

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """Types of events in the system."""
    # System events
    AGENT_START = "agent.start"
    AGENT_STOP = "agent.stop"
    AGENT_ERROR = "agent.error"
    
    # Message events
    MESSAGE_RECEIVED = "message.received"
    MESSAGE_SENT = "message.sent"
    MESSAGE_ERROR = "message.error"
    
    # Channel events
    CHANNEL_CONNECTED = "channel.connected"
    CHANNEL_DISCONNECTED = "channel.disconnected"
    CHANNEL_MESSAGE = "channel.message"
    
    # Tool events
    TOOL_CALLED = "tool.called"
    TOOL_COMPLETED = "tool.completed"
    TOOL_ERROR = "tool.error"
    
    # File events
    FILE_CREATED = "file.created"
    FILE_MODIFIED = "file.modified"
    FILE_DELETED = "file.deleted"
    
    # Git events
    GIT_COMMIT = "git.commit"
    GIT_PUSH = "git.push"
    GIT_PULL = "git.pull"
    
    # Webhook events
    WEBHOOK_RECEIVED = "webhook.received"
    WEBHOOK_GITHUB = "webhook.github"
    WEBHOOK_GITLAB = "webhook.gitlab"
    WEBHOOK_SLACK = "webhook.slack"
    WEBHOOK_STRIPE = "webhook.stripe"
    WEBHOOK_CUSTOM = "webhook.custom"
    
    # Schedule events
    SCHEDULE_TRIGGERED = "schedule.triggered"
    CRON_TRIGGERED = "cron.triggered"
    
    # Memory events
    MEMORY_ADDED = "memory.added"
    MEMORY_RECALLED = "memory.recalled"
    
    # Integration events
    EMAIL_RECEIVED = "email.received"
    CALENDAR_EVENT = "calendar.event"
    SLACK_MESSAGE = "slack.message"
    
    # Custom events
    CUSTOM = "custom"


@dataclass
class Event:
    """An event in the system."""
    id: str
    type: EventType
    source: str
    data: dict = field(default_factory=dict)
    timestamp: str = ""
    metadata: dict = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:12]
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value if isinstance(self.type, EventType) else self.type,
            "source": self.source,
            "data": self.data,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        event_type = data.get("type", "custom")
        try:
            event_type = EventType(event_type)
        except ValueError:
            event_type = EventType.CUSTOM
        return cls(
            id=data.get("id", ""),
            type=event_type,
            source=data.get("source", "unknown"),
            data=data.get("data", {}),
            timestamp=data.get("timestamp", ""),
            metadata=data.get("metadata", {}),
        )


EventHandler = Callable[[Event], Coroutine[Any, Any, None]]


class EventDispatcher:
    """Central event dispatcher for the system."""
    
    def __init__(self, workspace_dir: Path = None):
        self.workspace_dir = workspace_dir
        self._handlers: dict[EventType, list[EventHandler]] = {}
        self._global_handlers: list[EventHandler] = []
        self._event_log: list[Event] = []
        self._max_log_size = 1000
        self._running = False
        self._queue: asyncio.Queue = None
    
    def on(self, event_type: EventType, handler: EventHandler) -> None:
        """Register a handler for a specific event type."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        logger.debug(f"Registered handler for {event_type.value}")
    
    def on_all(self, handler: EventHandler) -> None:
        """Register a handler for all events."""
        self._global_handlers.append(handler)
    
    def off(self, event_type: EventType, handler: EventHandler) -> bool:
        """Remove a handler for a specific event type."""
        if event_type in self._handlers and handler in self._handlers[event_type]:
            self._handlers[event_type].remove(handler)
            return True
        return False
    
    async def emit(self, event: Event) -> None:
        """Emit an event to all registered handlers."""
        # Log the event
        self._event_log.append(event)
        if len(self._event_log) > self._max_log_size:
            self._event_log = self._event_log[-self._max_log_size:]
        
        logger.debug(f"Event emitted: {event.type.value} from {event.source}")
        
        # Call type-specific handlers
        handlers = self._handlers.get(event.type, [])
        for handler in handlers:
            try:
                await handler(event)
            except Exception as e:
                logger.error(f"Event handler error: {e}")
        
        # Call global handlers
        for handler in self._global_handlers:
            try:
                await handler(event)
            except Exception as e:
                logger.error(f"Global event handler error: {e}")
    
    def emit_sync(self, event: Event) -> None:
        """Emit an event synchronously (queues for async processing)."""
        if self._queue:
            self._queue.put_nowait(event)
        else:
            # Run in new event loop if none exists
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(self.emit(event))
                else:
                    loop.run_until_complete(self.emit(event))
            except RuntimeError:
                asyncio.run(self.emit(event))
    
    async def start(self) -> None:
        """Start the event dispatcher background processor."""
        self._running = True
        self._queue = asyncio.Queue()
        
        while self._running:
            try:
                event = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                await self.emit(event)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Event dispatcher error: {e}")
    
    def stop(self) -> None:
        """Stop the event dispatcher."""
        self._running = False
    
    def get_event_log(self, event_type: EventType = None, 
                      limit: int = 100) -> list[dict]:
        """Get recent events from the log."""
        events = self._event_log
        if event_type:
            events = [e for e in events if e.type == event_type]
        return [e.to_dict() for e in events[-limit:]]
    
    def clear_log(self) -> None:
        """Clear the event log."""
        self._event_log = []


# Convenience functions for creating events
def create_event(event_type: EventType, source: str, data: dict = None, 
                 metadata: dict = None) -> Event:
    """Create a new event."""
    return Event(
        id="",
        type=event_type,
        source=source,
        data=data or {},
        metadata=metadata or {},
    )


def message_event(channel: str, content: str, sender: str = None) -> Event:
    """Create a message received event."""
    return create_event(
        EventType.MESSAGE_RECEIVED,
        source=channel,
        data={"content": content, "sender": sender},
    )


def webhook_event(source: str, payload: dict, headers: dict = None) -> Event:
    """Create a webhook received event."""
    return create_event(
        EventType.WEBHOOK_RECEIVED,
        source=source,
        data={"payload": payload, "headers": headers or {}},
    )


def tool_event(tool_name: str, arguments: dict, result: Any = None, 
               error: str = None) -> Event:
    """Create a tool called/completed event."""
    event_type = EventType.TOOL_ERROR if error else (
        EventType.TOOL_COMPLETED if result is not None else EventType.TOOL_CALLED
    )
    return create_event(
        event_type,
        source=tool_name,
        data={"arguments": arguments, "result": result, "error": error},
    )
