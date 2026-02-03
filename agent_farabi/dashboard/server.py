"""Simple HTTP dashboard server."""

import json
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .aggregator import DataAggregator

logger = logging.getLogger(__name__)

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>agent_Farabi Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               background: #0f172a; color: #e2e8f0; line-height: 1.6; }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }
        header { display: flex; justify-content: space-between; align-items: center;
                 padding: 20px 0; border-bottom: 1px solid #334155; margin-bottom: 20px; }
        h1 { font-size: 1.5rem; color: #f8fafc; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 20px; }
        .card { background: #1e293b; border-radius: 12px; padding: 20px; border: 1px solid #334155; }
        .card-header { display: flex; justify-content: space-between; align-items: center;
                       margin-bottom: 15px; padding-bottom: 10px; border-bottom: 1px solid #334155; }
        .card-title { font-size: 1rem; font-weight: 600; color: #f8fafc; }
        .card-count { background: #3b82f6; color: #fff; padding: 2px 8px; border-radius: 10px; font-size: 0.75rem; }
        .item { padding: 12px; margin-bottom: 8px; background: #0f172a; border-radius: 8px; border-left: 3px solid #3b82f6; }
        .item.meeting { border-left-color: #22c55e; }
        .item.email { border-left-color: #f59e0b; }
        .item.message { border-left-color: #8b5cf6; }
        .item-title { font-weight: 500; color: #f8fafc; margin-bottom: 4px; }
        .item-meta { font-size: 0.8rem; color: #94a3b8; }
        .item-preview { font-size: 0.85rem; color: #cbd5e1; margin-top: 6px; }
        .integrations { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 20px; }
        .integration { display: flex; align-items: center; gap: 8px; padding: 8px 16px;
                       background: #1e293b; border-radius: 8px; border: 1px solid #334155; }
        .integration-dot { width: 8px; height: 8px; border-radius: 50%; background: #ef4444; }
        .integration-dot.connected { background: #22c55e; }
        .refresh-btn { background: #3b82f6; color: #fff; border: none; padding: 8px 16px;
                       border-radius: 6px; cursor: pointer; font-size: 0.85rem; }
        .refresh-btn:hover { background: #2563eb; }
        .empty { color: #64748b; text-align: center; padding: 40px; }
        .timestamp { font-size: 0.75rem; color: #64748b; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🤖 agent_Farabi Dashboard</h1>
            <p style="color:#64748b;font-size:0.85rem;margin-top:5px;">Your autonomous AI agent that works for you</p>
            <div>
                <span class="timestamp" id="last-update"></span>
                <button class="refresh-btn" onclick="loadData()">Refresh</button>
            </div>
        </header>
        <div class="integrations" id="integrations"></div>
        <div class="grid">
            <div class="card">
                <div class="card-header">
                    <span class="card-title">📅 Upcoming Meetings</span>
                    <span class="card-count" id="meeting-count">0</span>
                </div>
                <div id="meetings"></div>
            </div>
            <div class="card">
                <div class="card-header">
                    <span class="card-title">📧 Recent Emails</span>
                    <span class="card-count" id="email-count">0</span>
                </div>
                <div id="emails"></div>
            </div>
            <div class="card">
                <div class="card-header">
                    <span class="card-title">💬 Slack Messages</span>
                    <span class="card-count" id="message-count">0</span>
                </div>
                <div id="messages"></div>
            </div>
        </div>
    </div>
    <script>
        function formatRelative(isoString) {
            const date = new Date(isoString);
            const now = new Date();
            const diff = (date - now) / 1000 / 60;
            if (diff > 0 && diff < 60) return `in ${Math.round(diff)} min`;
            if (diff >= 60 && diff < 1440) return `in ${Math.round(diff/60)} hours`;
            if (diff < 0 && diff > -60) return `${Math.round(-diff)} min ago`;
            if (diff <= -60 && diff > -1440) return `${Math.round(-diff/60)} hours ago`;
            return date.toLocaleDateString();
        }
        function renderIntegrations(status) {
            document.getElementById('integrations').innerHTML = Object.entries(status).map(([name, info]) =>
                `<div class="integration"><div class="integration-dot ${info.authenticated ? 'connected' : ''}"></div>
                 <span>${name.replace('_', ' ')}</span>${info.team ? `<span class="item-meta">(${info.team})</span>` : ''}</div>`
            ).join('');
        }
        function renderMeetings(meetings) {
            document.getElementById('meeting-count').textContent = meetings.length;
            document.getElementById('meetings').innerHTML = meetings.length ? meetings.slice(0, 10).map(m =>
                `<div class="item meeting"><div class="item-title">${m.title}</div>
                 <div class="item-meta">${formatRelative(m.start)}${m.location ? ` · 📍 ${m.location}` : ''}</div></div>`
            ).join('') : '<div class="empty">No upcoming meetings</div>';
        }
        function renderEmails(emails) {
            document.getElementById('email-count').textContent = emails.length;
            document.getElementById('emails').innerHTML = emails.length ? emails.slice(0, 10).map(e =>
                `<div class="item email"><div class="item-title">${e.subject}</div>
                 <div class="item-meta">From: ${e.from || 'Unknown'} · ${formatRelative(e.received)}</div>
                 ${e.preview ? `<div class="item-preview">${e.preview.slice(0, 100)}...</div>` : ''}</div>`
            ).join('') : '<div class="empty">No recent emails</div>';
        }
        function renderMessages(messages) {
            document.getElementById('message-count').textContent = messages.length;
            document.getElementById('messages').innerHTML = messages.length ? messages.slice(0, 15).map(m =>
                `<div class="item message"><div class="item-title">${m.channel}</div>
                 <div class="item-meta">${formatRelative(m.timestamp)}</div>
                 <div class="item-preview">${m.text?.slice(0, 150) || ''}</div></div>`
            ).join('') : '<div class="empty">No recent messages</div>';
        }
        async function loadData() {
            try {
                const data = await (await fetch('/api/dashboard')).json();
                renderIntegrations(data.status || {});
                renderMeetings(data.meetings || []);
                renderEmails(data.emails || []);
                renderMessages(data.messages || []);
                document.getElementById('last-update').textContent = 'Updated: ' + new Date().toLocaleTimeString();
            } catch (error) { console.error('Failed to load data:', error); }
        }
        loadData();
        setInterval(loadData, 60000);
    </script>
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    aggregator: DataAggregator = None
    
    def log_message(self, format, *args):
        logger.debug(f"{self.address_string()} - {format % args}")
    
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/dashboard"):
            self._serve_html()
        elif parsed.path == "/api/dashboard":
            self._serve_dashboard_data()
        elif parsed.path == "/api/status":
            self._serve_status()
        else:
            self._send_404()
    
    def _serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(DASHBOARD_HTML.encode())
    
    def _serve_dashboard_data(self):
        try:
            self._send_json(self.aggregator.get_dashboard_data())
        except Exception as e:
            logger.error(f"Error getting dashboard data: {e}")
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_status(self):
        try:
            self._send_json(self.aggregator.get_integration_status())
        except Exception as e:
            self._send_json({"error": str(e)}, status=500)
    
    def _send_json(self, data: Any, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def _send_404(self):
        self.send_response(404)
        self.end_headers()


class DashboardServer:
    def __init__(self, credentials_dir: Path, host: str = "127.0.0.1", port: int = 8080):
        self.host = host
        self.port = port
        self.aggregator = DataAggregator(credentials_dir)
        self._server = None
    
    def start(self, blocking: bool = True):
        DashboardHandler.aggregator = self.aggregator
        self._server = HTTPServer((self.host, self.port), DashboardHandler)
        logger.info(f"Dashboard running at http://{self.host}:{self.port}")
        if blocking:
            try:
                self._server.serve_forever()
            except KeyboardInterrupt:
                self.stop()
        else:
            import threading
            threading.Thread(target=self._server.serve_forever, daemon=True).start()
    
    def stop(self):
        if self._server:
            self._server.shutdown()
            logger.info("Dashboard stopped")
