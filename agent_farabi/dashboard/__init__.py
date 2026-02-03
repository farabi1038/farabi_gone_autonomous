"""Dashboard for unified view of messages, emails, meetings, and multi-agent control."""

from .server import DashboardServer
from .aggregator import DataAggregator
from .unified import (
    UnifiedDashboardServer,
    UnifiedDataAggregator,
    run_unified_dashboard,
    EmailItem,
    MeetingItem,
    SlackMessageItem,
)
from .agents import (
    AgentsDashboardServer,
    MultiAgentDashboard,
    run_agents_dashboard,
    AgentActivity,
    AgentTask,
)

__all__ = [
    "DashboardServer",
    "DataAggregator",
    "UnifiedDashboardServer",
    "UnifiedDataAggregator",
    "run_unified_dashboard",
    "EmailItem",
    "MeetingItem",
    "SlackMessageItem",
    "AgentsDashboardServer",
    "MultiAgentDashboard",
    "run_agents_dashboard",
    "AgentActivity",
    "AgentTask",
]
