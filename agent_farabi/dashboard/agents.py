"""Multi-agent dashboard for monitoring and controlling multiple agents."""

import json
import logging
import asyncio
from dataclasses import dataclass, field, asdict
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, parse_qs
import threading
from queue import Queue

logger = logging.getLogger(__name__)


@dataclass
class AgentActivity:
    """Represents an agent activity/event."""
    id: str
    agent_id: str
    agent_name: str
    type: str  # message, tool_call, error, status_change
    content: str
    timestamp: str
    metadata: dict = field(default_factory=dict)


@dataclass
class AgentTask:
    """Represents a task assigned to an agent."""
    id: str
    agent_id: str
    prompt: str
    status: str  # pending, running, completed, failed
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    result: str | None = None
    error: str | None = None


class MultiAgentDashboard:
    """Dashboard for monitoring and controlling multiple agents."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self._manager = None
        self._activities: list[AgentActivity] = []
        self._tasks: dict[str, AgentTask] = {}
        self._task_queue: Queue = Queue()
        self._activity_lock = threading.Lock()
        self._max_activities = 500

    @property
    def manager(self):
        """Lazy load the instance manager."""
        if self._manager is None:
            from ..gateway import InstanceManager
            self._manager = InstanceManager(self.workspace_dir)
        return self._manager
    
    def add_activity(self, agent_id: str, agent_name: str, activity_type: str, 
                     content: str, metadata: dict = None) -> AgentActivity:
        """Add an activity to the log."""
        import uuid
        activity = AgentActivity(
            id=str(uuid.uuid4())[:8],
            agent_id=agent_id,
            agent_name=agent_name,
            type=activity_type,
            content=content,
            timestamp=datetime.utcnow().isoformat(),
            metadata=metadata or {},
        )
        with self._activity_lock:
            self._activities.append(activity)
            # Keep only recent activities
            if len(self._activities) > self._max_activities:
                self._activities = self._activities[-self._max_activities:]
        return activity
    
    def get_activities(self, agent_id: str = None, limit: int = 100) -> list[AgentActivity]:
        """Get recent activities, optionally filtered by agent."""
        with self._activity_lock:
            activities = self._activities.copy()
        if agent_id:
            activities = [a for a in activities if a.agent_id == agent_id]
        return activities[-limit:]
    
    def list_agents(self) -> list[dict]:
        """List all agents with their status."""
        return self.manager.list_instances()
    
    def get_agent(self, agent_id: str) -> dict | None:
        """Get agent details."""
        return self.manager.get_instance_status(agent_id)
    
    def create_agent(self, name: str, config: dict = None) -> dict:
        """Create a new agent."""
        instance = self.manager.create_instance(name, config)
        self.add_activity(instance.id, name, "status_change", f"Agent '{name}' created")
        return instance.to_dict()
    
    def start_agent(self, agent_id: str) -> bool:
        """Start an agent."""
        instance = self.manager.get_instance(agent_id)
        if not instance:
            return False
        result = self.manager.start_instance(agent_id)
        if result:
            self.add_activity(agent_id, instance.name, "status_change", "Agent started")
        return result
    
    def stop_agent(self, agent_id: str) -> bool:
        """Stop an agent."""
        instance = self.manager.get_instance(agent_id)
        if not instance:
            return False
        result = self.manager.stop_instance(agent_id)
        if result:
            self.add_activity(agent_id, instance.name, "status_change", "Agent stopped")
        return result
    
    def delete_agent(self, agent_id: str) -> bool:
        """Delete an agent."""
        instance = self.manager.get_instance(agent_id)
        if not instance:
            return False
        name = instance.name
        result = self.manager.delete_instance(agent_id)
        if result:
            self.add_activity(agent_id, name, "status_change", f"Agent '{name}' deleted")
        return result

    def send_prompt(self, agent_id: str, prompt: str, async_mode: bool = False) -> dict:
        """Send a prompt to an agent."""
        instance = self.manager.get_instance(agent_id)
        if not instance:
            return {"error": "Agent not found"}
        
        if instance.status != "running":
            # Auto-start if not running
            if not self.manager.start_instance(agent_id):
                return {"error": "Failed to start agent"}
        
        self.add_activity(agent_id, instance.name, "message", f"User: {prompt[:100]}...")
        
        if async_mode:
            # Create a task and queue it
            import uuid
            task = AgentTask(
                id=str(uuid.uuid4())[:8],
                agent_id=agent_id,
                prompt=prompt,
                status="pending",
                created_at=datetime.utcnow().isoformat(),
            )
            self._tasks[task.id] = task
            self._task_queue.put(task)
            return {"task_id": task.id, "status": "queued"}
        
        # Synchronous execution
        result = self.manager.send_message(agent_id, prompt)
        
        if "error" in result:
            self.add_activity(agent_id, instance.name, "error", result["error"])
        else:
            response_preview = result.get("text", "")[:200]
            self.add_activity(agent_id, instance.name, "message", f"Agent: {response_preview}...")
            if result.get("tool_calls"):
                for tool in result["tool_calls"]:
                    self.add_activity(
                        agent_id, instance.name, "tool_call",
                        f"Called: {tool.get('name', 'unknown')}",
                        metadata=tool
                    )
        
        return result
    
    def get_task(self, task_id: str) -> dict | None:
        """Get task status."""
        task = self._tasks.get(task_id)
        return asdict(task) if task else None
    
    def get_agent_history(self, agent_id: str) -> list[dict]:
        """Get conversation history for an agent."""
        return self.manager.get_instance_history(agent_id)
    
    def broadcast_prompt(self, prompt: str, agent_ids: list[str] = None) -> dict:
        """Send a prompt to multiple agents."""
        if agent_ids is None:
            # Send to all running agents
            agent_ids = [a["id"] for a in self.list_agents() if a["status"] == "running"]
        
        results = {}
        for agent_id in agent_ids:
            results[agent_id] = self.send_prompt(agent_id, prompt, async_mode=True)
        
        return {"agents": len(agent_ids), "results": results}
    
    def get_dashboard_data(self) -> dict:
        """Get all dashboard data."""
        agents = self.list_agents()
        return {
            "agents": agents,
            "activities": [asdict(a) for a in self.get_activities(limit=100)],
            "stats": {
                "total_agents": len(agents),
                "running": sum(1 for a in agents if a["status"] == "running"),
                "stopped": sum(1 for a in agents if a["status"] == "stopped"),
                "errors": sum(1 for a in agents if a["status"] == "error"),
                "total_messages": sum(a.get("message_count", 0) for a in agents),
            },
            "pending_tasks": len([t for t in self._tasks.values() if t.status == "pending"]),
            "timestamp": datetime.utcnow().isoformat(),
        }


AGENTS_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>agent_Farabi Multi-Agent Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               background: #0f172a; color: #e2e8f0; line-height: 1.6; }
        .container { display: grid; grid-template-columns: 320px 1fr 400px; height: 100vh; }
        
        /* Sidebar - Agent List */
        .sidebar { background: #1e293b; border-right: 1px solid #334155; display: flex; flex-direction: column; }
        .sidebar-header { padding: 20px; border-bottom: 1px solid #334155; }
        .sidebar-header h1 { font-size: 1.2rem; color: #f8fafc; display: flex; align-items: center; gap: 10px; }
        .stats-row { display: flex; gap: 10px; margin-top: 15px; }
        .stat { flex: 1; text-align: center; padding: 8px; background: #0f172a; border-radius: 8px; }
        .stat-value { font-size: 1.5rem; font-weight: 600; color: #f8fafc; }
        .stat-label { font-size: 0.7rem; color: #64748b; text-transform: uppercase; }
        .stat.running .stat-value { color: #22c55e; }
        .stat.error .stat-value { color: #ef4444; }
        
        .agent-list { flex: 1; overflow-y: auto; padding: 10px; }
        .agent-card { padding: 12px; background: #0f172a; border-radius: 10px; margin-bottom: 10px;
                      border: 1px solid #334155; cursor: pointer; transition: all 0.2s; }
        .agent-card:hover { border-color: #3b82f6; }
        .agent-card.selected { border-color: #3b82f6; background: #1e3a5f; }
        .agent-card.running { border-left: 3px solid #22c55e; }
        .agent-card.stopped { border-left: 3px solid #64748b; }
        .agent-card.error { border-left: 3px solid #ef4444; }
        .agent-name { font-weight: 500; color: #f8fafc; display: flex; justify-content: space-between; align-items: center; }
        .agent-status { font-size: 0.7rem; padding: 2px 8px; border-radius: 10px; }
        .agent-status.running { background: #166534; color: #86efac; }
        .agent-status.stopped { background: #334155; color: #94a3b8; }
        .agent-status.error { background: #7f1d1d; color: #fca5a5; }
        .agent-meta { font-size: 0.8rem; color: #64748b; margin-top: 5px; }
        .agent-actions { display: flex; gap: 5px; margin-top: 10px; }
        .agent-btn { flex: 1; padding: 5px; border: none; border-radius: 5px; cursor: pointer; font-size: 0.75rem; transition: all 0.2s; }
        .agent-btn.start { background: #166534; color: #86efac; }
        .agent-btn.stop { background: #7f1d1d; color: #fca5a5; }
        .agent-btn.delete { background: #334155; color: #94a3b8; }
        .agent-btn:hover { opacity: 0.8; }
        
        .new-agent-btn { margin: 10px; padding: 12px; background: #3b82f6; color: #fff; border: none;
                         border-radius: 8px; cursor: pointer; font-size: 0.9rem; transition: all 0.2s; }
        .new-agent-btn:hover { background: #2563eb; }
</style>
</head>
<body>
<div class="container">
    <!-- Sidebar -->
    <div class="sidebar">
        <div class="sidebar-header">
            <h1>🤖 agent_Farabi Multi-Agent</h1>
            <p style="color:#64748b;font-size:0.75rem;margin-top:5px;">Your autonomous AI agent that works for you</p>
            <div class="stats-row">
                <div class="stat running"><div class="stat-value" id="stat-running">0</div><div class="stat-label">Running</div></div>
                <div class="stat"><div class="stat-value" id="stat-total">0</div><div class="stat-label">Total</div></div>
                <div class="stat error"><div class="stat-value" id="stat-errors">0</div><div class="stat-label">Errors</div></div>
            </div>
        </div>
        <div class="agent-list" id="agent-list"></div>
        <button class="new-agent-btn" onclick="showCreateModal()">+ Create New Agent</button>
    </div>
"""

AGENTS_DASHBOARD_HTML += """
    <!-- Main Content - Chat Area -->
    <div class="main-content">
        <div class="chat-header" id="chat-header">
            <div class="chat-title">Select an agent to start chatting</div>
        </div>
        <div class="chat-messages" id="chat-messages">
            <div class="empty-state">
                <div class="empty-icon">🤖</div>
                <div class="empty-text">Select an agent from the sidebar or create a new one</div>
            </div>
        </div>
        <div class="chat-input-area" id="chat-input-area" style="display: none;">
            <textarea class="chat-input" id="chat-input" placeholder="Type your message..." rows="3"></textarea>
            <div class="chat-actions">
                <button class="send-btn" onclick="sendMessage()">Send</button>
                <button class="broadcast-btn" onclick="showBroadcastModal()">📢 Broadcast to All</button>
            </div>
        </div>
    </div>
    
    <!-- Activity Feed -->
    <div class="activity-feed">
        <div class="activity-header">
            <h2>📊 Activity Feed</h2>
            <button class="clear-btn" onclick="clearActivities()">Clear</button>
        </div>
        <div class="activity-list" id="activity-list"></div>
    </div>
</div>

<!-- Create Agent Modal -->
<div class="modal" id="create-modal">
    <div class="modal-content">
        <div class="modal-header">
            <h3>Create New Agent</h3>
            <button class="modal-close" onclick="hideCreateModal()">×</button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label>Agent Name</label>
                <input type="text" id="new-agent-name" placeholder="e.g., Research Assistant">
            </div>
            <div class="form-group">
                <label>Model (optional)</label>
                <select id="new-agent-model">
                    <option value="">Default (Bedrock Claude)</option>
                    <option value="anthropic.claude-3-5-sonnet-20241022-v2:0">Claude 3.5 Sonnet</option>
                    <option value="anthropic.claude-3-haiku-20240307-v1:0">Claude 3 Haiku</option>
                    <option value="gpt-4o">GPT-4o</option>
                    <option value="gpt-4o-mini">GPT-4o Mini</option>
                    <option value="llama3.2">Llama 3.2 (Ollama)</option>
                </select>
            </div>
            <div class="form-group">
                <label>System Prompt (optional)</label>
                <textarea id="new-agent-prompt" rows="4" placeholder="Custom instructions for this agent..."></textarea>
            </div>
        </div>
        <div class="modal-footer">
            <button class="modal-btn cancel" onclick="hideCreateModal()">Cancel</button>
            <button class="modal-btn primary" onclick="createAgent()">Create Agent</button>
        </div>
    </div>
</div>

<!-- Broadcast Modal -->
<div class="modal" id="broadcast-modal">
    <div class="modal-content">
        <div class="modal-header">
            <h3>📢 Broadcast to All Agents</h3>
            <button class="modal-close" onclick="hideBroadcastModal()">×</button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label>Message to broadcast</label>
                <textarea id="broadcast-message" rows="4" placeholder="This message will be sent to all running agents..."></textarea>
            </div>
            <div class="broadcast-targets" id="broadcast-targets"></div>
        </div>
        <div class="modal-footer">
            <button class="modal-btn cancel" onclick="hideBroadcastModal()">Cancel</button>
            <button class="modal-btn primary" onclick="broadcastMessage()">Send to All</button>
        </div>
    </div>
</div>
"""

AGENTS_DASHBOARD_HTML += """
<style>
    /* Main Content */
    .main-content { display: flex; flex-direction: column; background: #0f172a; }
    .chat-header { padding: 15px 20px; background: #1e293b; border-bottom: 1px solid #334155; }
    .chat-title { font-weight: 500; color: #f8fafc; }
    .chat-subtitle { font-size: 0.8rem; color: #64748b; }
    .chat-messages { flex: 1; overflow-y: auto; padding: 20px; }
    .empty-state { text-align: center; padding: 60px 20px; color: #64748b; }
    .empty-icon { font-size: 4rem; margin-bottom: 15px; }
    .empty-text { font-size: 1rem; }
    
    .message { margin-bottom: 15px; max-width: 80%; }
    .message.user { margin-left: auto; }
    .message.agent { margin-right: auto; }
    .message-content { padding: 12px 16px; border-radius: 12px; }
    .message.user .message-content { background: #3b82f6; color: #fff; border-bottom-right-radius: 4px; }
    .message.agent .message-content { background: #1e293b; color: #e2e8f0; border-bottom-left-radius: 4px; }
    .message-meta { font-size: 0.7rem; color: #64748b; margin-top: 5px; }
    .message.user .message-meta { text-align: right; }
    
    .chat-input-area { padding: 15px 20px; background: #1e293b; border-top: 1px solid #334155; }
    .chat-input { width: 100%; padding: 12px; background: #0f172a; border: 1px solid #334155; color: #f8fafc;
                  border-radius: 8px; resize: none; font-family: inherit; }
    .chat-input:focus { outline: none; border-color: #3b82f6; }
    .chat-actions { display: flex; gap: 10px; margin-top: 10px; }
    .send-btn { flex: 1; padding: 10px; background: #3b82f6; color: #fff; border: none; border-radius: 6px;
                cursor: pointer; font-size: 0.9rem; }
    .send-btn:hover { background: #2563eb; }
    .send-btn:disabled { background: #475569; cursor: not-allowed; }
    .broadcast-btn { padding: 10px 15px; background: #334155; color: #94a3b8; border: none; border-radius: 6px;
                     cursor: pointer; font-size: 0.85rem; }
    .broadcast-btn:hover { background: #475569; color: #f8fafc; }
    
    /* Activity Feed */
    .activity-feed { background: #1e293b; border-left: 1px solid #334155; display: flex; flex-direction: column; }
    .activity-header { padding: 15px 20px; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; }
    .activity-header h2 { font-size: 1rem; color: #f8fafc; }
    .clear-btn { padding: 5px 10px; background: transparent; border: 1px solid #334155; color: #64748b;
                 border-radius: 5px; cursor: pointer; font-size: 0.75rem; }
    .clear-btn:hover { border-color: #64748b; color: #94a3b8; }
    .activity-list { flex: 1; overflow-y: auto; padding: 10px; }
    
    .activity-item { padding: 10px; background: #0f172a; border-radius: 8px; margin-bottom: 8px;
                     border-left: 3px solid #334155; font-size: 0.85rem; }
    .activity-item.message { border-left-color: #3b82f6; }
    .activity-item.tool_call { border-left-color: #f59e0b; }
    .activity-item.error { border-left-color: #ef4444; }
    .activity-item.status_change { border-left-color: #22c55e; }
    .activity-agent { font-weight: 500; color: #94a3b8; font-size: 0.75rem; }
    .activity-content { color: #e2e8f0; margin-top: 3px; word-break: break-word; }
    .activity-time { font-size: 0.7rem; color: #64748b; margin-top: 5px; }
    
    /* Modal */
    .modal { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.7);
             align-items: center; justify-content: center; z-index: 1000; }
    .modal.show { display: flex; }
    .modal-content { background: #1e293b; border-radius: 12px; width: 450px; max-width: 90%; border: 1px solid #334155; }
    .modal-header { padding: 15px 20px; border-bottom: 1px solid #334155; display: flex; justify-content: space-between; align-items: center; }
    .modal-header h3 { font-size: 1.1rem; color: #f8fafc; }
    .modal-close { background: none; border: none; color: #64748b; font-size: 1.5rem; cursor: pointer; }
    .modal-body { padding: 20px; }
    .modal-footer { padding: 15px 20px; border-top: 1px solid #334155; display: flex; justify-content: flex-end; gap: 10px; }
    .form-group { margin-bottom: 15px; }
    .form-group label { display: block; font-size: 0.85rem; color: #94a3b8; margin-bottom: 5px; }
    .form-group input, .form-group select, .form-group textarea { width: 100%; padding: 10px; background: #0f172a;
        border: 1px solid #334155; color: #f8fafc; border-radius: 6px; font-family: inherit; }
    .form-group input:focus, .form-group select:focus, .form-group textarea:focus { outline: none; border-color: #3b82f6; }
    .modal-btn { padding: 10px 20px; border: none; border-radius: 6px; cursor: pointer; font-size: 0.9rem; }
    .modal-btn.cancel { background: #334155; color: #94a3b8; }
    .modal-btn.primary { background: #3b82f6; color: #fff; }
    .modal-btn:hover { opacity: 0.9; }
    .broadcast-targets { margin-top: 15px; padding: 10px; background: #0f172a; border-radius: 6px; font-size: 0.85rem; color: #94a3b8; }
    
    /* Loading */
    .loading { display: inline-block; width: 16px; height: 16px; border: 2px solid #334155;
               border-top-color: #3b82f6; border-radius: 50%; animation: spin 1s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
</style>
"""

AGENTS_DASHBOARD_HTML += """
<script>
let dashboardData = { agents: [], activities: [], stats: {} };
let selectedAgentId = null;
let chatHistory = {};

function formatTime(isoString) {
    if (!isoString) return '';
    const date = new Date(isoString);
    const now = new Date();
    const diff = (now - date) / 1000;
    if (diff < 60) return 'just now';
    if (diff < 3600) return `${Math.floor(diff/60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff/3600)}h ago`;
    return date.toLocaleDateString();
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function renderAgentList(agents) {
    document.getElementById('stat-total').textContent = agents.length;
    document.getElementById('stat-running').textContent = agents.filter(a => a.status === 'running').length;
    document.getElementById('stat-errors').textContent = agents.filter(a => a.status === 'error').length;
    
    const list = document.getElementById('agent-list');
    if (!agents.length) {
        list.innerHTML = '<div class="empty-state"><div class="empty-text">No agents yet</div></div>';
        return;
    }
    
    list.innerHTML = agents.map(agent => `
        <div class="agent-card ${agent.status} ${agent.id === selectedAgentId ? 'selected' : ''}" 
             onclick="selectAgent('${agent.id}')">
            <div class="agent-name">
                <span>${escapeHtml(agent.name)}</span>
                <span class="agent-status ${agent.status}">${agent.status}</span>
            </div>
            <div class="agent-meta">
                ${agent.message_count || 0} messages · ${formatTime(agent.last_activity || agent.created_at)}
            </div>
            <div class="agent-actions" onclick="event.stopPropagation()">
                ${agent.status === 'running' 
                    ? `<button class="agent-btn stop" onclick="stopAgent('${agent.id}')">Stop</button>`
                    : `<button class="agent-btn start" onclick="startAgent('${agent.id}')">Start</button>`}
                <button class="agent-btn delete" onclick="deleteAgent('${agent.id}')">Delete</button>
            </div>
        </div>
    `).join('');
}

function renderActivities(activities) {
    const list = document.getElementById('activity-list');
    if (!activities.length) {
        list.innerHTML = '<div class="empty-state"><div class="empty-text">No activity yet</div></div>';
        return;
    }
    
    list.innerHTML = activities.slice().reverse().map(a => `
        <div class="activity-item ${a.type}">
            <div class="activity-agent">${escapeHtml(a.agent_name)}</div>
            <div class="activity-content">${escapeHtml(a.content)}</div>
            <div class="activity-time">${formatTime(a.timestamp)}</div>
        </div>
    `).join('');
}

function selectAgent(agentId) {
    selectedAgentId = agentId;
    const agent = dashboardData.agents.find(a => a.id === agentId);
    if (!agent) return;
    
    // Update UI
    document.querySelectorAll('.agent-card').forEach(c => c.classList.remove('selected'));
    document.querySelector(`.agent-card[onclick*="${agentId}"]`)?.classList.add('selected');
    
    document.getElementById('chat-header').innerHTML = `
        <div class="chat-title">${escapeHtml(agent.name)}</div>
        <div class="chat-subtitle">Status: ${agent.status} · ${agent.message_count || 0} messages</div>
    `;
    
    document.getElementById('chat-input-area').style.display = 'block';
    
    // Load chat history
    loadChatHistory(agentId);
}

async function loadChatHistory(agentId) {
    try {
        const response = await fetch(`/api/agents/${agentId}/history`);
        const data = await response.json();
        chatHistory[agentId] = data.history || [];
        renderChatMessages(agentId);
    } catch (error) {
        console.error('Failed to load history:', error);
    }
}

function renderChatMessages(agentId) {
    const messages = chatHistory[agentId] || [];
    const container = document.getElementById('chat-messages');
    
    if (!messages.length) {
        container.innerHTML = `<div class="empty-state">
            <div class="empty-icon">💬</div>
            <div class="empty-text">Start a conversation with this agent</div>
        </div>`;
        return;
    }
    
    container.innerHTML = messages.map(msg => {
        const isUser = msg.role === 'user';
        const content = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content);
        return `
            <div class="message ${isUser ? 'user' : 'agent'}">
                <div class="message-content">${escapeHtml(content)}</div>
                <div class="message-meta">${isUser ? 'You' : 'Agent'}</div>
            </div>
        `;
    }).join('');
    
    container.scrollTop = container.scrollHeight;
}
"""

AGENTS_DASHBOARD_HTML += """
async function sendMessage() {
    if (!selectedAgentId) return;
    const input = document.getElementById('chat-input');
    const message = input.value.trim();
    if (!message) return;
    
    input.value = '';
    const sendBtn = document.querySelector('.send-btn');
    sendBtn.disabled = true;
    sendBtn.innerHTML = '<span class="loading"></span> Sending...';
    
    // Add user message to UI immediately
    if (!chatHistory[selectedAgentId]) chatHistory[selectedAgentId] = [];
    chatHistory[selectedAgentId].push({ role: 'user', content: message });
    renderChatMessages(selectedAgentId);
    
    try {
        const response = await fetch(`/api/agents/${selectedAgentId}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message })
        });
        const data = await response.json();
        
        if (data.error) {
            chatHistory[selectedAgentId].push({ role: 'assistant', content: `Error: ${data.error}` });
        } else {
            chatHistory[selectedAgentId].push({ role: 'assistant', content: data.text || 'No response' });
        }
        renderChatMessages(selectedAgentId);
        loadData(); // Refresh activities
    } catch (error) {
        chatHistory[selectedAgentId].push({ role: 'assistant', content: `Error: ${error.message}` });
        renderChatMessages(selectedAgentId);
    } finally {
        sendBtn.disabled = false;
        sendBtn.textContent = 'Send';
    }
}

async function startAgent(agentId) {
    try {
        await fetch(`/api/agents/${agentId}/start`, { method: 'POST' });
        loadData();
    } catch (error) {
        console.error('Failed to start agent:', error);
    }
}

async function stopAgent(agentId) {
    try {
        await fetch(`/api/agents/${agentId}/stop`, { method: 'POST' });
        loadData();
    } catch (error) {
        console.error('Failed to stop agent:', error);
    }
}

async function deleteAgent(agentId) {
    if (!confirm('Are you sure you want to delete this agent?')) return;
    try {
        await fetch(`/api/agents/${agentId}`, { method: 'DELETE' });
        if (selectedAgentId === agentId) {
            selectedAgentId = null;
            document.getElementById('chat-header').innerHTML = '<div class="chat-title">Select an agent to start chatting</div>';
            document.getElementById('chat-messages').innerHTML = '<div class="empty-state"><div class="empty-icon">🤖</div><div class="empty-text">Select an agent from the sidebar or create a new one</div></div>';
            document.getElementById('chat-input-area').style.display = 'none';
        }
        loadData();
    } catch (error) {
        console.error('Failed to delete agent:', error);
    }
}

function showCreateModal() {
    document.getElementById('create-modal').classList.add('show');
    document.getElementById('new-agent-name').focus();
}

function hideCreateModal() {
    document.getElementById('create-modal').classList.remove('show');
    document.getElementById('new-agent-name').value = '';
    document.getElementById('new-agent-model').value = '';
    document.getElementById('new-agent-prompt').value = '';
}

async function createAgent() {
    const name = document.getElementById('new-agent-name').value.trim();
    if (!name) {
        alert('Please enter an agent name');
        return;
    }
    
    const config = {};
    const model = document.getElementById('new-agent-model').value;
    const prompt = document.getElementById('new-agent-prompt').value.trim();
    if (model) config.model_id = model;
    if (prompt) config.system_prompt = prompt;
    
    try {
        await fetch('/api/agents', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, config })
        });
        hideCreateModal();
        loadData();
    } catch (error) {
        console.error('Failed to create agent:', error);
        alert('Failed to create agent');
    }
}

function showBroadcastModal() {
    const runningAgents = dashboardData.agents.filter(a => a.status === 'running');
    document.getElementById('broadcast-targets').innerHTML = runningAgents.length
        ? `Will send to ${runningAgents.length} running agent(s): ${runningAgents.map(a => a.name).join(', ')}`
        : 'No running agents to broadcast to';
    document.getElementById('broadcast-modal').classList.add('show');
    document.getElementById('broadcast-message').focus();
}

function hideBroadcastModal() {
    document.getElementById('broadcast-modal').classList.remove('show');
    document.getElementById('broadcast-message').value = '';
}

async function broadcastMessage() {
    const message = document.getElementById('broadcast-message').value.trim();
    if (!message) {
        alert('Please enter a message');
        return;
    }
    
    try {
        await fetch('/api/agents/broadcast', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message })
        });
        hideBroadcastModal();
        loadData();
    } catch (error) {
        console.error('Failed to broadcast:', error);
        alert('Failed to broadcast message');
    }
}

function clearActivities() {
    document.getElementById('activity-list').innerHTML = '<div class="empty-state"><div class="empty-text">No activity yet</div></div>';
}

async function loadData() {
    try {
        const response = await fetch('/api/dashboard');
        dashboardData = await response.json();
        renderAgentList(dashboardData.agents || []);
        renderActivities(dashboardData.activities || []);
    } catch (error) {
        console.error('Failed to load data:', error);
    }
}

// Handle Enter key in chat input
document.getElementById('chat-input').addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

// Initial load
loadData();
// Auto-refresh every 5 seconds
setInterval(loadData, 5000);
</script>
</body>
</html>"""


class AgentsDashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler for multi-agent dashboard."""
    dashboard: MultiAgentDashboard = None
    
    def log_message(self, format, *args):
        logger.debug(f"{self.address_string()} - {format % args}")
    
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        if path in ("/", "/agents"):
            self._serve_html()
        elif path == "/api/dashboard":
            self._serve_dashboard_data()
        elif path == "/api/agents":
            self._serve_agents_list()
        elif path.startswith("/api/agents/") and path.endswith("/history"):
            agent_id = path.split("/")[3]
            self._serve_agent_history(agent_id)
        elif path.startswith("/api/agents/"):
            agent_id = path.split("/")[3]
            self._serve_agent_details(agent_id)
        else:
            self._send_404()
    
    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        content_length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(content_length)) if content_length > 0 else {}
        
        if path == "/api/agents":
            self._create_agent(body)
        elif path == "/api/agents/broadcast":
            self._broadcast_message(body)
        elif path.startswith("/api/agents/") and path.endswith("/chat"):
            agent_id = path.split("/")[3]
            self._send_chat(agent_id, body)
        elif path.startswith("/api/agents/") and path.endswith("/start"):
            agent_id = path.split("/")[3]
            self._start_agent(agent_id)
        elif path.startswith("/api/agents/") and path.endswith("/stop"):
            agent_id = path.split("/")[3]
            self._stop_agent(agent_id)
        else:
            self._send_404()
    
    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        if path.startswith("/api/agents/"):
            agent_id = path.split("/")[3]
            self._delete_agent(agent_id)
        else:
            self._send_404()
    
    def _serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(AGENTS_DASHBOARD_HTML.encode())
    
    def _serve_dashboard_data(self):
        try:
            self._send_json(self.dashboard.get_dashboard_data())
        except Exception as e:
            logger.error(f"Error getting dashboard data: {e}")
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_agents_list(self):
        try:
            self._send_json({"agents": self.dashboard.list_agents()})
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_agent_details(self, agent_id: str):
        try:
            agent = self.dashboard.get_agent(agent_id)
            if agent:
                self._send_json(agent)
            else:
                self._send_json({"error": "Agent not found"}, status=404)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_agent_history(self, agent_id: str):
        try:
            history = self.dashboard.get_agent_history(agent_id)
            self._send_json({"history": history})
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _create_agent(self, body: dict):
        try:
            name = body.get("name")
            if not name:
                self._send_json({"error": "Name required"}, status=400)
                return
            config = body.get("config", {})
            agent = self.dashboard.create_agent(name, config)
            self._send_json(agent)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _send_chat(self, agent_id: str, body: dict):
        try:
            message = body.get("message")
            if not message:
                self._send_json({"error": "Message required"}, status=400)
                return
            result = self.dashboard.send_prompt(agent_id, message)
            self._send_json(result)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _start_agent(self, agent_id: str):
        try:
            success = self.dashboard.start_agent(agent_id)
            self._send_json({"success": success})
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _stop_agent(self, agent_id: str):
        try:
            success = self.dashboard.stop_agent(agent_id)
            self._send_json({"success": success})
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _delete_agent(self, agent_id: str):
        try:
            success = self.dashboard.delete_agent(agent_id)
            self._send_json({"success": success})
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _broadcast_message(self, body: dict):
        try:
            message = body.get("message")
            if not message:
                self._send_json({"error": "Message required"}, status=400)
                return
            result = self.dashboard.broadcast_prompt(message)
            self._send_json(result)
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _send_json(self, data: Any, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, default=str).encode())
    
    def _send_404(self):
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"error": "Not found"}).encode())


class AgentsDashboardServer:
    """Multi-agent dashboard server."""
    
    def __init__(self, workspace_dir: Path, host: str = "127.0.0.1", port: int = 8081):
        self.host = host
        self.port = port
        self.workspace_dir = workspace_dir
        self.dashboard = MultiAgentDashboard(workspace_dir)
        self._server = None
    
    def start(self, blocking: bool = True):
        """Start the dashboard server."""
        AgentsDashboardHandler.dashboard = self.dashboard
        self._server = HTTPServer((self.host, self.port), AgentsDashboardHandler)
        
        logger.info(f"Multi-Agent Dashboard running at http://{self.host}:{self.port}")
        print(f"\n🤖 agent_Farabi Multi-Agent Dashboard")
        print(f"   URL: http://{self.host}:{self.port}")
        print(f"   Press Ctrl+C to stop\n")
        
        if blocking:
            try:
                self._server.serve_forever()
            except KeyboardInterrupt:
                self.stop()
        else:
            import threading
            thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            thread.start()
            return thread
    
    def stop(self):
        """Stop the dashboard server."""
        if self._server:
            self._server.shutdown()
            logger.info("Multi-Agent Dashboard stopped")
            print("\n✅ Dashboard stopped")


def run_agents_dashboard(workspace_dir: Path, host: str = "127.0.0.1", port: int = 8081):
    """Convenience function to run the multi-agent dashboard."""
    server = AgentsDashboardServer(workspace_dir, host, port)
    server.start(blocking=True)
