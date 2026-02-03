"""Gateway for managing multiple agent instances and IDE communication."""

from .manager import InstanceManager, AgentInstance
from .server import GatewayServer, run_gateway

__all__ = ["InstanceManager", "AgentInstance", "GatewayServer", "run_gateway"]
