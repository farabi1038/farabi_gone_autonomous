"""Heartbeat scheduler for proactive agent behavior."""

import asyncio
import json
import logging
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable
import uuid

logger = logging.getLogger(__name__)


class TriggerType(str, Enum):
    """Types of heartbeat triggers."""
    INTERVAL = "interval"      # Run every N minutes
    CRON = "cron"              # Cron-style schedule
    TIME = "time"              # Specific time of day
    EVENT = "event"            # On specific events
    CONDITION = "condition"    # When condition is met


@dataclass
class HeartbeatTask:
    """A scheduled proactive task."""
    id: str
    name: str
    trigger_type: TriggerType
    trigger_config: dict
    action: str  # Prompt to send to agent
    enabled: bool = True
    last_run: str | None = None
    next_run: str | None = None
    run_count: int = 0
    metadata: dict = None
    
    def to_dict(self) -> dict:
        d = asdict(self)
        d["trigger_type"] = self.trigger_type.value
        return d
    
    @classmethod
    def from_dict(cls, data: dict) -> "HeartbeatTask":
        data["trigger_type"] = TriggerType(data["trigger_type"])
        return cls(**data)


class HeartbeatScheduler:
    """Manages proactive agent behaviors on schedules."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.tasks_file = workspace_dir / "heartbeat" / "tasks.json"
        self.tasks_file.parent.mkdir(parents=True, exist_ok=True)
        
        self._tasks: dict[str, HeartbeatTask] = {}
        self._running = False
        self._action_handler: Callable[[str], Any] | None = None
        self._load_tasks()
    
    def _load_tasks(self) -> None:
        """Load tasks from disk."""
        if self.tasks_file.exists():
            try:
                data = json.loads(self.tasks_file.read_text())
                for task_data in data.get("tasks", []):
                    task = HeartbeatTask.from_dict(task_data)
                    self._tasks[task.id] = task
            except Exception as e:
                logger.error(f"Failed to load heartbeat tasks: {e}")
    
    def _save_tasks(self) -> None:
        """Save tasks to disk."""
        data = {"tasks": [t.to_dict() for t in self._tasks.values()]}
        self.tasks_file.write_text(json.dumps(data, indent=2))
    
    def on_action(self, handler: Callable[[str], Any]) -> None:
        """Set the handler for executing proactive actions."""
        self._action_handler = handler
    
    def add_task(self, name: str, trigger_type: TriggerType, trigger_config: dict,
                 action: str, metadata: dict = None) -> HeartbeatTask:
        """Add a new heartbeat task."""
        task = HeartbeatTask(
            id=str(uuid.uuid4())[:8],
            name=name,
            trigger_type=trigger_type,
            trigger_config=trigger_config,
            action=action,
            metadata=metadata or {},
        )
        task.next_run = self._calculate_next_run(task)
        self._tasks[task.id] = task
        self._save_tasks()
        logger.info(f"Added heartbeat task: {name} ({task.id})")
        return task
    
    def remove_task(self, task_id: str) -> bool:
        """Remove a heartbeat task."""
        if task_id in self._tasks:
            del self._tasks[task_id]
            self._save_tasks()
            return True
        return False
    
    def enable_task(self, task_id: str) -> bool:
        """Enable a task."""
        if task_id in self._tasks:
            self._tasks[task_id].enabled = True
            self._save_tasks()
            return True
        return False
    
    def disable_task(self, task_id: str) -> bool:
        """Disable a task."""
        if task_id in self._tasks:
            self._tasks[task_id].enabled = False
            self._save_tasks()
            return True
        return False
    
    def list_tasks(self) -> list[dict]:
        """List all tasks."""
        return [t.to_dict() for t in self._tasks.values()]
    
    def _calculate_next_run(self, task: HeartbeatTask) -> str:
        """Calculate the next run time for a task."""
        now = datetime.utcnow()
        
        if task.trigger_type == TriggerType.INTERVAL:
            minutes = task.trigger_config.get("minutes", 60)
            return (now + timedelta(minutes=minutes)).isoformat()
        
        elif task.trigger_type == TriggerType.TIME:
            hour = task.trigger_config.get("hour", 9)
            minute = task.trigger_config.get("minute", 0)
            next_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if next_time <= now:
                next_time += timedelta(days=1)
            return next_time.isoformat()
        
        elif task.trigger_type == TriggerType.CRON:
            # Simplified cron - just use interval for now
            return (now + timedelta(hours=1)).isoformat()
        
        return now.isoformat()
    
    async def _check_and_run_tasks(self) -> None:
        """Check all tasks and run those that are due."""
        now = datetime.utcnow()
        
        for task in self._tasks.values():
            if not task.enabled or not task.next_run:
                continue
            
            next_run = datetime.fromisoformat(task.next_run)
            if now >= next_run:
                await self._execute_task(task)
    
    async def _execute_task(self, task: HeartbeatTask) -> None:
        """Execute a heartbeat task."""
        logger.info(f"Executing heartbeat task: {task.name}")
        
        try:
            if self._action_handler:
                await asyncio.to_thread(self._action_handler, task.action)
            
            task.last_run = datetime.utcnow().isoformat()
            task.run_count += 1
            task.next_run = self._calculate_next_run(task)
            self._save_tasks()
            
        except Exception as e:
            logger.error(f"Heartbeat task {task.name} failed: {e}")
    
    async def start(self) -> None:
        """Start the heartbeat scheduler."""
        self._running = True
        logger.info("Heartbeat scheduler started")
        
        while self._running:
            await self._check_and_run_tasks()
            await asyncio.sleep(60)  # Check every minute
    
    def stop(self) -> None:
        """Stop the heartbeat scheduler."""
        self._running = False
        logger.info("Heartbeat scheduler stopped")
    
    # Convenience methods for common tasks
    def add_daily_reminder(self, name: str, hour: int, minute: int, action: str) -> HeartbeatTask:
        """Add a daily reminder at a specific time."""
        return self.add_task(
            name=name,
            trigger_type=TriggerType.TIME,
            trigger_config={"hour": hour, "minute": minute},
            action=action,
        )
    
    def add_interval_check(self, name: str, minutes: int, action: str) -> HeartbeatTask:
        """Add a recurring check at an interval."""
        return self.add_task(
            name=name,
            trigger_type=TriggerType.INTERVAL,
            trigger_config={"minutes": minutes},
            action=action,
        )
