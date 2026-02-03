"""Multi-instance agent manager."""

import json
import logging
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any
from threading import Lock

logger = logging.getLogger(__name__)


@dataclass
class AgentInstance:
    id: str
    name: str
    created_at: str
    config: dict = field(default_factory=dict)
    status: str = "stopped"
    last_activity: str | None = None
    message_count: int = 0
    error: str | None = None
    
    def to_dict(self) -> dict:
        return asdict(self)


class InstanceManager:
    """Manages multiple agent instances."""
    
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.instances_dir = base_dir / "instances"
        self.instances_dir.mkdir(parents=True, exist_ok=True)
        self._instances: dict[str, AgentInstance] = {}
        self._agents: dict[str, Any] = {}
        self._lock = Lock()
        self._load_instances()
    
    def _load_instances(self) -> None:
        index_file = self.instances_dir / "index.json"
        if index_file.exists():
            try:
                data = json.loads(index_file.read_text())
                for inst_data in data.get("instances", []):
                    inst = AgentInstance(**inst_data)
                    inst.status = "stopped"
                    self._instances[inst.id] = inst
            except Exception as e:
                logger.error(f"Error loading instances: {e}")
    
    def _save_instances(self) -> None:
        index_file = self.instances_dir / "index.json"
        data = {"instances": [inst.to_dict() for inst in self._instances.values()],
                "updated_at": datetime.utcnow().isoformat()}
        index_file.write_text(json.dumps(data, indent=2))
    
    def _get_instance_dir(self, instance_id: str) -> Path:
        return self.instances_dir / instance_id
    
    def list_instances(self) -> list[dict]:
        return [inst.to_dict() for inst in self._instances.values()]
    
    def get_instance(self, instance_id: str) -> AgentInstance | None:
        return self._instances.get(instance_id)
    
    def create_instance(self, name: str, config: dict | None = None) -> AgentInstance:
        instance_id = str(uuid.uuid4())[:8]
        instance = AgentInstance(id=instance_id, name=name, created_at=datetime.utcnow().isoformat(), config=config or {})
        inst_dir = self._get_instance_dir(instance_id)
        inst_dir.mkdir(parents=True, exist_ok=True)
        (inst_dir / "credentials").mkdir(exist_ok=True)
        (inst_dir / "history").mkdir(exist_ok=True)
        (inst_dir / "config.json").write_text(json.dumps(config or {}, indent=2))
        with self._lock:
            self._instances[instance_id] = instance
            self._save_instances()
        logger.info(f"Created instance: {name} ({instance_id})")
        return instance
    
    def delete_instance(self, instance_id: str) -> bool:
        if instance_id not in self._instances:
            return False
        self.stop_instance(instance_id)
        inst_dir = self._get_instance_dir(instance_id)
        if inst_dir.exists():
            import shutil
            shutil.rmtree(inst_dir)
        with self._lock:
            del self._instances[instance_id]
            self._save_instances()
        logger.info(f"Deleted instance: {instance_id}")
        return True
    
    def start_instance(self, instance_id: str) -> bool:
        instance = self._instances.get(instance_id)
        if not instance:
            return False
        if instance.status == "running":
            return True
        try:
            from ..config import AgentConfig
            from ..agent import Agent
            inst_dir = self._get_instance_dir(instance_id)
            config_file = inst_dir / "config.json"
            config = AgentConfig()
            if config_file.exists():
                inst_config = json.loads(config_file.read_text())
                if "model_id" in inst_config:
                    config.model.model_id = inst_config["model_id"]
                if "region" in inst_config:
                    config.aws.region = inst_config["region"]
                if "system_prompt" in inst_config:
                    config.model.system_prompt = inst_config["system_prompt"]
            config.workspace_dir = inst_dir
            agent = Agent(config)
            with self._lock:
                self._agents[instance_id] = agent
                instance.status = "running"
                instance.last_activity = datetime.utcnow().isoformat()
                self._save_instances()
            logger.info(f"Started instance: {instance_id}")
            return True
        except Exception as e:
            logger.error(f"Error starting instance {instance_id}: {e}")
            instance.status = "error"
            instance.error = str(e)
            return False
    
    def stop_instance(self, instance_id: str) -> bool:
        instance = self._instances.get(instance_id)
        if not instance:
            return False
        with self._lock:
            if instance_id in self._agents:
                del self._agents[instance_id]
            instance.status = "stopped"
            self._save_instances()
        logger.info(f"Stopped instance: {instance_id}")
        return True
    
    def send_message(self, instance_id: str, message: str) -> dict:
        instance = self._instances.get(instance_id)
        if not instance:
            return {"error": "Instance not found"}
        if instance.status != "running":
            return {"error": "Instance not running"}
        agent = self._agents.get(instance_id)
        if not agent:
            return {"error": "Agent not initialized"}
        try:
            response = agent.chat(message)
            with self._lock:
                instance.message_count += 1
                instance.last_activity = datetime.utcnow().isoformat()
                self._save_instances()
            return {"text": response.text, "tool_calls": response.tool_calls, "usage": response.usage}
        except Exception as e:
            logger.error(f"Error in instance {instance_id}: {e}")
            return {"error": str(e)}
    
    def get_instance_history(self, instance_id: str) -> list[dict]:
        agent = self._agents.get(instance_id)
        return agent.get_history() if agent else []
    
    def get_instance_status(self, instance_id: str) -> dict:
        instance = self._instances.get(instance_id)
        if not instance:
            return {"error": "Instance not found"}
        status = instance.to_dict()
        if instance_id in self._agents:
            agent = self._agents[instance_id]
            status["history_length"] = len(agent.history)
            status["tools"] = list(agent.tools.tools.keys())
        return status
    
    def update_instance_config(self, instance_id: str, config: dict) -> bool:
        instance = self._instances.get(instance_id)
        if not instance:
            return False
        inst_dir = self._get_instance_dir(instance_id)
        config_file = inst_dir / "config.json"
        existing = json.loads(config_file.read_text()) if config_file.exists() else {}
        existing.update(config)
        config_file.write_text(json.dumps(existing, indent=2))
        with self._lock:
            instance.config = existing
            self._save_instances()
        if instance.status == "running":
            self.stop_instance(instance_id)
            self.start_instance(instance_id)
        return True
