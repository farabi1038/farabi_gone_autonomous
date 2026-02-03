"""Event-driven automation system with webhooks."""

from .dispatcher import EventDispatcher, Event, EventType
from .webhooks import WebhookServer, WebhookHandler
from .triggers import TriggerManager, Trigger, TriggerCondition

__all__ = [
    "EventDispatcher", "Event", "EventType",
    "WebhookServer", "WebhookHandler",
    "TriggerManager", "Trigger", "TriggerCondition",
]
