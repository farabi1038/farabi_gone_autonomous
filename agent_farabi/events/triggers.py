"""Trigger manager for event-driven automation."""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable
import uuid

from .dispatcher import Event, EventType

logger = logging.getLogger(__name__)


class ConditionOperator(str, Enum):
    """Operators for trigger conditions."""
    EQUALS = "eq"
    NOT_EQUALS = "neq"
    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"
    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"
    MATCHES = "matches"  # Regex
    GREATER_THAN = "gt"
    LESS_THAN = "lt"
    IN = "in"
    NOT_IN = "not_in"
    EXISTS = "exists"
    NOT_EXISTS = "not_exists"


@dataclass
class TriggerCondition:
    """A condition that must be met for a trigger to fire."""
    field: str  # Path to field in event data, e.g., "data.action"
    operator: ConditionOperator
    value: Any = None
    
    def evaluate(self, event: Event) -> bool:
        """Evaluate the condition against an event."""
        # Get field value from event
        field_value = self._get_field_value(event, self.field)
        
        if self.operator == ConditionOperator.EXISTS:
            return field_value is not None
        
        if self.operator == ConditionOperator.NOT_EXISTS:
            return field_value is None
        
        if field_value is None:
            return False
        
        if self.operator == ConditionOperator.EQUALS:
            return field_value == self.value
        
        elif self.operator == ConditionOperator.NOT_EQUALS:
            return field_value != self.value
        
        elif self.operator == ConditionOperator.CONTAINS:
            return self.value in str(field_value)
        
        elif self.operator == ConditionOperator.NOT_CONTAINS:
            return self.value not in str(field_value)
        
        elif self.operator == ConditionOperator.STARTS_WITH:
            return str(field_value).startswith(str(self.value))
        
        elif self.operator == ConditionOperator.ENDS_WITH:
            return str(field_value).endswith(str(self.value))
        
        elif self.operator == ConditionOperator.MATCHES:
            return bool(re.match(str(self.value), str(field_value)))
        
        elif self.operator == ConditionOperator.GREATER_THAN:
            return float(field_value) > float(self.value)
        
        elif self.operator == ConditionOperator.LESS_THAN:
            return float(field_value) < float(self.value)
        
        elif self.operator == ConditionOperator.IN:
            return field_value in self.value
        
        elif self.operator == ConditionOperator.NOT_IN:
            return field_value not in self.value
        
        return False
    
    def _get_field_value(self, event: Event, field_path: str) -> Any:
        """Get a nested field value from an event."""
        parts = field_path.split(".")
        value = event.__dict__
        
        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            elif hasattr(value, part):
                value = getattr(value, part)
            else:
                return None
        
        return value
    
    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "operator": self.operator.value,
            "value": self.value,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "TriggerCondition":
        return cls(
            field=data["field"],
            operator=ConditionOperator(data["operator"]),
            value=data.get("value"),
        )


@dataclass
class TriggerAction:
    """An action to execute when a trigger fires."""
    type: str  # "agent_prompt", "webhook", "command", "skill"
    config: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {"type": self.type, "config": self.config}
    
    @classmethod
    def from_dict(cls, data: dict) -> "TriggerAction":
        return cls(type=data["type"], config=data.get("config", {}))


@dataclass
class Trigger:
    """A trigger that fires actions based on events."""
    id: str
    name: str
    description: str
    event_types: list[EventType]
    conditions: list[TriggerCondition]
    actions: list[TriggerAction]
    enabled: bool = True
    cooldown_seconds: int = 0  # Minimum time between firings
    max_fires_per_hour: int = 0  # Rate limit (0 = unlimited)
    last_fired: str = ""
    fire_count: int = 0
    created_at: str = ""
    
    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:8]
        if not self.created_at:
            self.created_at = datetime.utcnow().isoformat()
    
    def matches(self, event: Event) -> bool:
        """Check if an event matches this trigger."""
        # Check event type
        if event.type not in self.event_types:
            return False
        
        # Check all conditions (AND logic)
        for condition in self.conditions:
            if not condition.evaluate(event):
                return False
        
        return True
    
    def can_fire(self) -> bool:
        """Check if the trigger can fire (cooldown/rate limit)."""
        if not self.enabled:
            return False
        
        now = datetime.utcnow()
        
        # Check cooldown
        if self.cooldown_seconds > 0 and self.last_fired:
            last = datetime.fromisoformat(self.last_fired)
            if (now - last).total_seconds() < self.cooldown_seconds:
                return False
        
        # Check rate limit (simplified - just check fire count)
        if self.max_fires_per_hour > 0:
            # Reset count if more than an hour since last fire
            if self.last_fired:
                last = datetime.fromisoformat(self.last_fired)
                if (now - last).total_seconds() > 3600:
                    self.fire_count = 0
            
            if self.fire_count >= self.max_fires_per_hour:
                return False
        
        return True
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "event_types": [et.value for et in self.event_types],
            "conditions": [c.to_dict() for c in self.conditions],
            "actions": [a.to_dict() for a in self.actions],
            "enabled": self.enabled,
            "cooldown_seconds": self.cooldown_seconds,
            "max_fires_per_hour": self.max_fires_per_hour,
            "last_fired": self.last_fired,
            "fire_count": self.fire_count,
            "created_at": self.created_at,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Trigger":
        return cls(
            id=data.get("id", ""),
            name=data["name"],
            description=data.get("description", ""),
            event_types=[EventType(et) for et in data.get("event_types", [])],
            conditions=[TriggerCondition.from_dict(c) for c in data.get("conditions", [])],
            actions=[TriggerAction.from_dict(a) for a in data.get("actions", [])],
            enabled=data.get("enabled", True),
            cooldown_seconds=data.get("cooldown_seconds", 0),
            max_fires_per_hour=data.get("max_fires_per_hour", 0),
            last_fired=data.get("last_fired", ""),
            fire_count=data.get("fire_count", 0),
            created_at=data.get("created_at", ""),
        )


class TriggerManager:
    """Manages event triggers and automation rules."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.config_file = workspace_dir / "triggers" / "config.json"
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        
        self._triggers: dict[str, Trigger] = {}
        self._action_handlers: dict[str, Callable] = {}
        self._fire_log: list[dict] = []
        
        self._load_triggers()
        self._register_default_handlers()
    
    def _load_triggers(self) -> None:
        """Load triggers from disk."""
        if self.config_file.exists():
            try:
                data = json.loads(self.config_file.read_text())
                for trigger_data in data.get("triggers", []):
                    trigger = Trigger.from_dict(trigger_data)
                    self._triggers[trigger.id] = trigger
            except Exception as e:
                logger.error(f"Failed to load triggers: {e}")
    
    def _save_triggers(self) -> None:
        """Save triggers to disk."""
        data = {"triggers": [t.to_dict() for t in self._triggers.values()]}
        self.config_file.write_text(json.dumps(data, indent=2))
    
    def _register_default_handlers(self) -> None:
        """Register default action handlers."""
        self._action_handlers["log"] = self._handle_log_action
    
    async def _handle_log_action(self, action: TriggerAction, event: Event) -> None:
        """Handle log action."""
        message = action.config.get("message", f"Trigger fired for event {event.id}")
        logger.info(f"[TRIGGER] {message}")
    
    def register_action_handler(self, action_type: str, 
                                handler: Callable[[TriggerAction, Event], Any]) -> None:
        """Register a handler for an action type."""
        self._action_handlers[action_type] = handler
    
    def create_trigger(self, name: str, description: str,
                       event_types: list[EventType],
                       conditions: list[TriggerCondition] = None,
                       actions: list[TriggerAction] = None,
                       cooldown_seconds: int = 0,
                       max_fires_per_hour: int = 0) -> Trigger:
        """Create a new trigger."""
        trigger = Trigger(
            id="",
            name=name,
            description=description,
            event_types=event_types,
            conditions=conditions or [],
            actions=actions or [],
            cooldown_seconds=cooldown_seconds,
            max_fires_per_hour=max_fires_per_hour,
        )
        self._triggers[trigger.id] = trigger
        self._save_triggers()
        logger.info(f"Created trigger: {name} ({trigger.id})")
        return trigger
    
    def delete_trigger(self, trigger_id: str) -> bool:
        """Delete a trigger."""
        if trigger_id in self._triggers:
            del self._triggers[trigger_id]
            self._save_triggers()
            return True
        return False
    
    def enable_trigger(self, trigger_id: str) -> bool:
        """Enable a trigger."""
        if trigger_id in self._triggers:
            self._triggers[trigger_id].enabled = True
            self._save_triggers()
            return True
        return False
    
    def disable_trigger(self, trigger_id: str) -> bool:
        """Disable a trigger."""
        if trigger_id in self._triggers:
            self._triggers[trigger_id].enabled = False
            self._save_triggers()
            return True
        return False
    
    def list_triggers(self) -> list[dict]:
        """List all triggers."""
        return [t.to_dict() for t in self._triggers.values()]
    
    def get_trigger(self, trigger_id: str) -> Trigger | None:
        """Get a trigger by ID."""
        return self._triggers.get(trigger_id)
    
    async def process_event(self, event: Event) -> list[str]:
        """Process an event and fire matching triggers."""
        fired_triggers = []
        
        for trigger in self._triggers.values():
            if trigger.matches(event) and trigger.can_fire():
                await self._fire_trigger(trigger, event)
                fired_triggers.append(trigger.id)
        
        return fired_triggers
    
    async def _fire_trigger(self, trigger: Trigger, event: Event) -> None:
        """Fire a trigger's actions."""
        logger.info(f"Firing trigger: {trigger.name} for event {event.id}")
        
        # Update trigger state
        trigger.last_fired = datetime.utcnow().isoformat()
        trigger.fire_count += 1
        self._save_triggers()
        
        # Log the fire
        self._fire_log.append({
            "trigger_id": trigger.id,
            "trigger_name": trigger.name,
            "event_id": event.id,
            "event_type": event.type.value,
            "timestamp": trigger.last_fired,
        })
        
        # Execute actions
        for action in trigger.actions:
            handler = self._action_handlers.get(action.type)
            if handler:
                try:
                    await handler(action, event)
                except Exception as e:
                    logger.error(f"Action {action.type} failed: {e}")
            else:
                logger.warning(f"No handler for action type: {action.type}")
    
    def get_fire_log(self, trigger_id: str = None, limit: int = 100) -> list[dict]:
        """Get recent trigger fires."""
        log = self._fire_log
        if trigger_id:
            log = [f for f in log if f["trigger_id"] == trigger_id]
        return log[-limit:]
    
    # Convenience methods for common triggers
    def on_message(self, name: str, action: TriggerAction,
                   channel: str = None, contains: str = None) -> Trigger:
        """Create a trigger for incoming messages."""
        conditions = []
        if channel:
            conditions.append(TriggerCondition(
                field="source",
                operator=ConditionOperator.EQUALS,
                value=channel,
            ))
        if contains:
            conditions.append(TriggerCondition(
                field="data.content",
                operator=ConditionOperator.CONTAINS,
                value=contains,
            ))
        
        return self.create_trigger(
            name=name,
            description=f"Trigger on message: {contains or 'any'}",
            event_types=[EventType.MESSAGE_RECEIVED, EventType.CHANNEL_MESSAGE],
            conditions=conditions,
            actions=[action],
        )
    
    def on_webhook(self, name: str, action: TriggerAction,
                   source: str = None, event_type: str = None) -> Trigger:
        """Create a trigger for webhook events."""
        conditions = []
        if source:
            conditions.append(TriggerCondition(
                field="source",
                operator=ConditionOperator.EQUALS,
                value=source,
            ))
        if event_type:
            conditions.append(TriggerCondition(
                field="data.payload.type",
                operator=ConditionOperator.EQUALS,
                value=event_type,
            ))
        
        return self.create_trigger(
            name=name,
            description=f"Trigger on webhook from {source or 'any'}",
            event_types=[EventType.WEBHOOK_RECEIVED, EventType.WEBHOOK_GITHUB,
                        EventType.WEBHOOK_SLACK, EventType.WEBHOOK_CUSTOM],
            conditions=conditions,
            actions=[action],
        )
    
    def on_file_change(self, name: str, action: TriggerAction,
                       pattern: str = None) -> Trigger:
        """Create a trigger for file changes."""
        conditions = []
        if pattern:
            conditions.append(TriggerCondition(
                field="data.path",
                operator=ConditionOperator.MATCHES,
                value=pattern,
            ))
        
        return self.create_trigger(
            name=name,
            description=f"Trigger on file change: {pattern or 'any'}",
            event_types=[EventType.FILE_CREATED, EventType.FILE_MODIFIED,
                        EventType.FILE_DELETED],
            conditions=conditions,
            actions=[action],
        )
