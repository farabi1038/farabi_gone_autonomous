"""Enhanced unified dashboard with tabs for emails, meetings, and Slack messages."""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)


@dataclass
class EmailItem:
    """Unified email representation."""
    id: str
    source: str  # gmail, outlook
    subject: str
    sender: str
    sender_name: str
    recipients: list[str]
    date: str
    preview: str
    is_unread: bool = False
    has_attachments: bool = False
    labels: list[str] = field(default_factory=list)


@dataclass
class MeetingItem:
    """Unified meeting representation."""
    id: str
    source: str  # google, outlook
    title: str
    start: str
    end: str
    location: str | None = None
    attendees: list[str] = field(default_factory=list)
    join_url: str | None = None
    description: str | None = None
    is_online: bool = False


@dataclass
class SlackMessageItem:
    """Unified Slack message representation."""
    id: str
    channel_id: str
    channel_name: str
    user_id: str | None
    user_name: str | None
    text: str
    timestamp: str
    thread_ts: str | None = None
    reply_count: int = 0
    reactions: list[dict] = field(default_factory=list)


class UnifiedDataAggregator:
    """Enhanced data aggregator for unified dashboard."""
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self._gmail = None
        self._google_cal = None
        self._outlook = None
        self._slack = None
        self._user_cache: dict[str, str] = {}
    
    def _get_gmail(self):
        if self._gmail is None:
            try:
                from ..integrations.gmail import GmailIntegration
                self._gmail = GmailIntegration(self.credentials_dir)
                self._gmail.authenticate()
            except ImportError:
                logger.warning("Gmail integration not available")
            except Exception as e:
                logger.error(f"Gmail authentication failed: {e}")
        return self._gmail
    
    def _get_google_calendar(self):
        if self._google_cal is None:
            try:
                from ..integrations.google_calendar import GoogleCalendarIntegration
                self._google_cal = GoogleCalendarIntegration(self.credentials_dir)
            except ImportError:
                logger.warning("Google Calendar integration not available")
        return self._google_cal
    
    def _get_outlook(self):
        if self._outlook is None:
            try:
                from ..integrations.outlook import OutlookIntegration
                self._outlook = OutlookIntegration(self.credentials_dir)
            except ImportError:
                logger.warning("Outlook integration not available")
        return self._outlook
    
    def _get_slack(self):
        if self._slack is None:
            try:
                from ..integrations.slack import SlackIntegration
                self._slack = SlackIntegration(self.credentials_dir)
            except ImportError:
                logger.warning("Slack integration not available")
        return self._slack

    def get_integration_status(self) -> dict[str, dict]:
        """Get status of all integrations."""
        status = {}
        
        # Gmail
        gmail = self._get_gmail()
        if gmail:
            status["gmail"] = {
                "configured": True,
                "authenticated": gmail.is_authenticated(),
                "unread_count": gmail.get_unread_count() if gmail.is_authenticated() else 0,
            }
        
        # Google Calendar
        gcal = self._get_google_calendar()
        if gcal:
            status["google_calendar"] = {
                "configured": gcal.is_configured(),
                "authenticated": gcal.is_authenticated() if gcal.is_configured() else False,
            }
        
        # Outlook
        outlook = self._get_outlook()
        if outlook:
            status["outlook"] = {
                "configured": outlook.is_configured(),
                "authenticated": outlook.is_authenticated() if outlook.is_configured() else False,
                "unread_count": outlook.get_unread_count() if outlook.is_configured() and outlook.is_authenticated() else 0,
            }
        
        # Slack
        slack = self._get_slack()
        if slack:
            status["slack"] = {"configured": slack.is_configured(), "authenticated": False, "team": None}
            if slack.is_configured():
                try:
                    result = slack.test_connection()
                    status["slack"]["authenticated"] = result.get("ok", False)
                    status["slack"]["team"] = result.get("team")
                except Exception:
                    pass
        
        return status

    def get_emails(self, source: str = "all", limit: int = 30, unread_only: bool = False) -> list[EmailItem]:
        """Get emails from Gmail and/or Outlook."""
        emails = []
        
        # Gmail emails
        if source in ("all", "gmail"):
            gmail = self._get_gmail()
            if gmail and gmail.is_authenticated():
                try:
                    query = "is:unread" if unread_only else None
                    for msg in gmail.list_messages(query=query, max_results=limit):
                        emails.append(EmailItem(
                            id=f"gmail_{msg.id}",
                            source="gmail",
                            subject=msg.subject or "(No subject)",
                            sender=msg.sender,
                            sender_name=msg.sender_name or msg.sender,
                            recipients=msg.recipients,
                            date=msg.date,
                            preview=msg.snippet[:200] if msg.snippet else "",
                            is_unread=msg.is_unread,
                            has_attachments=len(msg.attachments) > 0,
                            labels=msg.labels,
                        ))
                except Exception as e:
                    logger.error(f"Error fetching Gmail: {e}")
        
        # Outlook emails
        if source in ("all", "outlook"):
            outlook = self._get_outlook()
            if outlook and outlook.is_configured() and outlook.is_authenticated():
                try:
                    for email in outlook.get_emails(unread_only=unread_only, max_results=limit):
                        emails.append(EmailItem(
                            id=f"outlook_{email['id']}",
                            source="outlook",
                            subject=email.get("subject") or "(No subject)",
                            sender=email.get("from") or "",
                            sender_name=email.get("from") or "",
                            recipients=email.get("to", []),
                            date=email.get("received") or "",
                            preview=email.get("preview") or "",
                            is_unread=not email.get("is_read", True),
                            has_attachments=email.get("has_attachments", False),
                        ))
                except Exception as e:
                    logger.error(f"Error fetching Outlook emails: {e}")
        
        # Sort by date (newest first)
        emails.sort(key=lambda e: e.date, reverse=True)
        return emails[:limit]

    def get_meetings(self, source: str = "all", hours: int = 48) -> list[MeetingItem]:
        """Get meetings from Google Calendar and/or Outlook."""
        meetings = []
        now = datetime.utcnow()
        end = now + timedelta(hours=hours)
        
        # Google Calendar
        if source in ("all", "google"):
            gcal = self._get_google_calendar()
            if gcal and gcal.is_configured() and gcal.is_authenticated():
                try:
                    for event in gcal.get_events(time_min=now, time_max=end):
                        meetings.append(MeetingItem(
                            id=f"gcal_{event['id']}",
                            source="google",
                            title=event.get("summary") or "(No title)",
                            start=event.get("start") or "",
                            end=event.get("end") or "",
                            location=event.get("location"),
                            attendees=event.get("attendees", []),
                            description=event.get("description"),
                        ))
                except Exception as e:
                    logger.error(f"Error fetching Google Calendar: {e}")
        
        # Outlook Calendar
        if source in ("all", "outlook"):
            outlook = self._get_outlook()
            if outlook and outlook.is_configured() and outlook.is_authenticated():
                try:
                    for event in outlook.get_events(start=now, end=end):
                        meetings.append(MeetingItem(
                            id=f"outlook_{event['id']}",
                            source="outlook",
                            title=event.get("subject") or "(No title)",
                            start=event.get("start") or "",
                            end=event.get("end") or "",
                            location=event.get("location"),
                            attendees=event.get("attendees", []),
                            join_url=event.get("online_meeting_url"),
                            description=event.get("body"),
                            is_online=event.get("is_online_meeting", False),
                        ))
                except Exception as e:
                    logger.error(f"Error fetching Outlook calendar: {e}")
        
        # Sort by start time
        meetings.sort(key=lambda m: m.start)
        return meetings

    def _get_slack_username(self, user_id: str) -> str:
        """Get Slack username from cache or API."""
        if not user_id:
            return "Unknown"
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        
        slack = self._get_slack()
        if slack:
            try:
                user_info = slack.get_user_info(user_id)
                name = user_info.get("real_name") or user_info.get("name") or user_id
                self._user_cache[user_id] = name
                return name
            except Exception:
                pass
        return user_id
    
    def get_slack_messages(self, limit: int = 50, channel_id: str = None) -> list[SlackMessageItem]:
        """Get recent Slack messages."""
        messages = []
        slack = self._get_slack()
        
        if not slack or not slack.is_configured():
            return messages
        
        try:
            result = slack.test_connection()
            if not result.get("ok"):
                return messages
            
            if channel_id:
                # Get messages from specific channel
                channel_info = slack.get_channel_info(channel_id)
                channel_name = channel_info.get("name", channel_id)
                for msg in slack.get_messages(channel_id, limit=limit):
                    if msg.get("text"):
                        messages.append(SlackMessageItem(
                            id=f"slack_{channel_id}_{msg['ts']}",
                            channel_id=channel_id,
                            channel_name=f"#{channel_name}",
                            user_id=msg.get("user"),
                            user_name=self._get_slack_username(msg.get("user")),
                            text=msg.get("text", "")[:500],
                            timestamp=datetime.fromtimestamp(float(msg["ts"])).isoformat(),
                            thread_ts=msg.get("thread_ts"),
                            reply_count=msg.get("reply_count", 0),
                        ))
            else:
                # Get messages from all member channels
                channels = slack.list_channels()
                for channel in channels[:10]:  # Limit to 10 channels
                    if channel.get("is_member"):
                        channel_name = channel.get("name", channel["id"])
                        for msg in slack.get_messages(channel["id"], limit=10):
                            if msg.get("text"):
                                messages.append(SlackMessageItem(
                                    id=f"slack_{channel['id']}_{msg['ts']}",
                                    channel_id=channel["id"],
                                    channel_name=f"#{channel_name}",
                                    user_id=msg.get("user"),
                                    user_name=self._get_slack_username(msg.get("user")),
                                    text=msg.get("text", "")[:500],
                                    timestamp=datetime.fromtimestamp(float(msg["ts"])).isoformat(),
                                    thread_ts=msg.get("thread_ts"),
                                    reply_count=msg.get("reply_count", 0),
                                ))
        except Exception as e:
            logger.error(f"Error fetching Slack messages: {e}")
        
        # Sort by timestamp (newest first)
        messages.sort(key=lambda m: m.timestamp, reverse=True)
        return messages[:limit]

    def get_slack_channels(self) -> list[dict]:
        """Get list of Slack channels."""
        slack = self._get_slack()
        if not slack or not slack.is_configured():
            return []
        try:
            result = slack.test_connection()
            if result.get("ok"):
                return slack.list_channels()
        except Exception as e:
            logger.error(f"Error fetching Slack channels: {e}")
        return []
    
    def get_dashboard_data(self) -> dict:
        """Get all dashboard data."""
        return {
            "status": self.get_integration_status(),
            "emails": [asdict(e) for e in self.get_emails(limit=30)],
            "meetings": [asdict(m) for m in self.get_meetings(hours=48)],
            "messages": [asdict(m) for m in self.get_slack_messages(limit=50)],
            "channels": self.get_slack_channels(),
            "timestamp": datetime.utcnow().isoformat(),
        }


UNIFIED_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>agent_Farabi Unified Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               background: #0f172a; color: #e2e8f0; line-height: 1.6; }
        .container { max-width: 1600px; margin: 0 auto; padding: 20px; }
        
        /* Header */
        header { display: flex; justify-content: space-between; align-items: center;
                 padding: 20px 0; border-bottom: 1px solid #334155; margin-bottom: 20px; }
        h1 { font-size: 1.5rem; color: #f8fafc; display: flex; align-items: center; gap: 10px; }
        .header-actions { display: flex; align-items: center; gap: 15px; }
        .timestamp { font-size: 0.75rem; color: #64748b; }
        .refresh-btn { background: #3b82f6; color: #fff; border: none; padding: 8px 16px;
                       border-radius: 6px; cursor: pointer; font-size: 0.85rem; transition: background 0.2s; }
        .refresh-btn:hover { background: #2563eb; }
        .refresh-btn:disabled { background: #475569; cursor: not-allowed; }
        
        /* Integration Status */
        .integrations { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 20px; }
        .integration { display: flex; align-items: center; gap: 8px; padding: 8px 16px;
                       background: #1e293b; border-radius: 8px; border: 1px solid #334155; }
        .integration-dot { width: 8px; height: 8px; border-radius: 50%; background: #ef4444; }
        .integration-dot.connected { background: #22c55e; }
        .integration-badge { background: #3b82f6; color: #fff; padding: 1px 6px; border-radius: 10px; font-size: 0.7rem; }
        
        /* Tabs */
        .tabs { display: flex; gap: 5px; margin-bottom: 20px; border-bottom: 1px solid #334155; padding-bottom: 10px; }
        .tab { padding: 10px 20px; background: transparent; border: none; color: #94a3b8; cursor: pointer;
               font-size: 0.95rem; border-radius: 6px 6px 0 0; transition: all 0.2s; display: flex; align-items: center; gap: 8px; }
        .tab:hover { background: #1e293b; color: #f8fafc; }
        .tab.active { background: #1e293b; color: #f8fafc; border-bottom: 2px solid #3b82f6; }
        .tab-count { background: #334155; padding: 2px 8px; border-radius: 10px; font-size: 0.75rem; }
        .tab.active .tab-count { background: #3b82f6; }
        
        /* Tab Content */
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        
        /* Filters */
        .filters { display: flex; gap: 10px; margin-bottom: 15px; flex-wrap: wrap; align-items: center; }
        .filter-btn { padding: 6px 12px; background: #1e293b; border: 1px solid #334155; color: #94a3b8;
                      border-radius: 6px; cursor: pointer; font-size: 0.8rem; transition: all 0.2s; }
        .filter-btn:hover, .filter-btn.active { background: #334155; color: #f8fafc; border-color: #3b82f6; }
        .search-input { padding: 8px 12px; background: #1e293b; border: 1px solid #334155; color: #f8fafc;
                        border-radius: 6px; font-size: 0.85rem; width: 250px; }
        .search-input::placeholder { color: #64748b; }
        .search-input:focus { outline: none; border-color: #3b82f6; }
</style>
</head>
<body>
<div class="container">
    <header>
        <h1>🤖 agent_Farabi Dashboard</h1>
        <p style="color:#64748b;font-size:0.85rem;margin-top:5px;">Your autonomous AI agent that works for you</p>
        <div class="header-actions">
            <span class="timestamp" id="last-update"></span>
            <button class="refresh-btn" id="refresh-btn" onclick="loadData()">↻ Refresh</button>
        </div>
    </header>
    <div class="integrations" id="integrations"></div>
    <div class="tabs">
        <button class="tab active" data-tab="emails" onclick="switchTab('emails')">
            📧 Emails <span class="tab-count" id="email-count">0</span>
        </button>
        <button class="tab" data-tab="meetings" onclick="switchTab('meetings')">
            📅 Meetings <span class="tab-count" id="meeting-count">0</span>
        </button>
        <button class="tab" data-tab="slack" onclick="switchTab('slack')">
            💬 Slack <span class="tab-count" id="slack-count">0</span>
        </button>
    </div>
"""

UNIFIED_DASHBOARD_HTML += """
    <!-- Emails Tab -->
    <div class="tab-content active" id="tab-emails">
        <div class="filters">
            <button class="filter-btn active" data-source="all" onclick="filterEmails('all')">All</button>
            <button class="filter-btn" data-source="gmail" onclick="filterEmails('gmail')">Gmail</button>
            <button class="filter-btn" data-source="outlook" onclick="filterEmails('outlook')">Outlook</button>
            <button class="filter-btn" data-source="unread" onclick="filterEmails('unread')">Unread Only</button>
            <input type="text" class="search-input" placeholder="Search emails..." id="email-search" oninput="searchEmails()">
        </div>
        <div class="items-list" id="emails-list"></div>
    </div>
    
    <!-- Meetings Tab -->
    <div class="tab-content" id="tab-meetings">
        <div class="filters">
            <button class="filter-btn active" data-source="all" onclick="filterMeetings('all')">All</button>
            <button class="filter-btn" data-source="google" onclick="filterMeetings('google')">Google</button>
            <button class="filter-btn" data-source="outlook" onclick="filterMeetings('outlook')">Outlook</button>
            <button class="filter-btn" data-source="today" onclick="filterMeetings('today')">Today</button>
        </div>
        <div class="items-list" id="meetings-list"></div>
    </div>
    
    <!-- Slack Tab -->
    <div class="tab-content" id="tab-slack">
        <div class="filters">
            <select class="search-input" id="channel-filter" onchange="filterSlackChannel()">
                <option value="all">All Channels</option>
            </select>
            <input type="text" class="search-input" placeholder="Search messages..." id="slack-search" oninput="searchSlack()">
        </div>
        <div class="items-list" id="slack-list"></div>
    </div>
</div>
<style>
    /* Items List */
    .items-list { display: flex; flex-direction: column; gap: 10px; max-height: calc(100vh - 300px); overflow-y: auto; }
    
    /* Email Item */
    .email-item { display: flex; gap: 15px; padding: 15px; background: #1e293b; border-radius: 10px;
                  border: 1px solid #334155; cursor: pointer; transition: all 0.2s; }
    .email-item:hover { border-color: #3b82f6; transform: translateX(3px); }
    .email-item.unread { border-left: 3px solid #f59e0b; }
    .email-item.unread .email-subject { font-weight: 600; }
    .email-source { width: 50px; height: 50px; border-radius: 8px; display: flex; align-items: center;
                    justify-content: center; font-size: 1.5rem; flex-shrink: 0; }
    .email-source.gmail { background: #dc2626; }
    .email-source.outlook { background: #0078d4; }
    .email-content { flex: 1; min-width: 0; }
    .email-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 5px; }
    .email-subject { font-weight: 500; color: #f8fafc; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 600px; }
    .email-date { font-size: 0.75rem; color: #64748b; white-space: nowrap; }
    .email-sender { font-size: 0.85rem; color: #94a3b8; margin-bottom: 5px; }
    .email-preview { font-size: 0.85rem; color: #64748b; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .email-badges { display: flex; gap: 5px; margin-top: 8px; }
    .badge { padding: 2px 8px; border-radius: 4px; font-size: 0.7rem; }
    .badge.attachment { background: #334155; color: #94a3b8; }
    .badge.label { background: #1e40af; color: #93c5fd; }
"""

UNIFIED_DASHBOARD_HTML += """
    /* Meeting Item */
    .meeting-item { display: flex; gap: 15px; padding: 15px; background: #1e293b; border-radius: 10px;
                    border: 1px solid #334155; transition: all 0.2s; }
    .meeting-item:hover { border-color: #22c55e; }
    .meeting-item.soon { border-left: 3px solid #22c55e; animation: pulse 2s infinite; }
    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.8; } }
    .meeting-time { width: 80px; text-align: center; flex-shrink: 0; }
    .meeting-time-start { font-size: 1.1rem; font-weight: 600; color: #f8fafc; }
    .meeting-time-end { font-size: 0.75rem; color: #64748b; }
    .meeting-time-date { font-size: 0.7rem; color: #94a3b8; margin-top: 3px; }
    .meeting-content { flex: 1; min-width: 0; }
    .meeting-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 5px; }
    .meeting-title { font-weight: 500; color: #f8fafc; }
    .meeting-source { font-size: 0.7rem; padding: 2px 8px; border-radius: 4px; }
    .meeting-source.google { background: #166534; color: #86efac; }
    .meeting-source.outlook { background: #1e40af; color: #93c5fd; }
    .meeting-location { font-size: 0.85rem; color: #94a3b8; display: flex; align-items: center; gap: 5px; }
    .meeting-attendees { font-size: 0.8rem; color: #64748b; margin-top: 5px; }
    .meeting-join { display: inline-block; margin-top: 8px; padding: 5px 12px; background: #22c55e; color: #fff;
                    border-radius: 5px; font-size: 0.8rem; text-decoration: none; }
    .meeting-join:hover { background: #16a34a; }
    
    /* Slack Item */
    .slack-item { display: flex; gap: 15px; padding: 15px; background: #1e293b; border-radius: 10px;
                  border: 1px solid #334155; transition: all 0.2s; }
    .slack-item:hover { border-color: #8b5cf6; }
    .slack-item.has-thread { border-left: 3px solid #8b5cf6; }
    .slack-avatar { width: 40px; height: 40px; border-radius: 8px; background: #334155; display: flex;
                    align-items: center; justify-content: center; font-size: 1rem; flex-shrink: 0; color: #94a3b8; }
    .slack-content { flex: 1; min-width: 0; }
    .slack-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }
    .slack-user { font-weight: 500; color: #f8fafc; }
    .slack-channel { font-size: 0.8rem; color: #8b5cf6; background: #1e1b4b; padding: 2px 8px; border-radius: 4px; }
    .slack-time { font-size: 0.75rem; color: #64748b; }
    .slack-text { font-size: 0.9rem; color: #cbd5e1; word-wrap: break-word; }
    .slack-meta { display: flex; gap: 10px; margin-top: 8px; font-size: 0.75rem; color: #64748b; }
    .slack-replies { color: #8b5cf6; }
    
    /* Empty State */
    .empty-state { text-align: center; padding: 60px 20px; color: #64748b; }
    .empty-state-icon { font-size: 3rem; margin-bottom: 15px; }
    .empty-state-text { font-size: 1rem; }
    
    /* Loading */
    .loading { text-align: center; padding: 40px; color: #64748b; }
    .spinner { display: inline-block; width: 30px; height: 30px; border: 3px solid #334155;
               border-top-color: #3b82f6; border-radius: 50%; animation: spin 1s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
</style>
"""

UNIFIED_DASHBOARD_HTML += """
<script>
let dashboardData = { emails: [], meetings: [], messages: [], channels: [], status: {} };
let currentEmailFilter = 'all';
let currentMeetingFilter = 'all';
let currentChannelFilter = 'all';

function switchTab(tabName) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    document.querySelector(`[data-tab="${tabName}"]`).classList.add('active');
    document.getElementById(`tab-${tabName}`).classList.add('active');
}

function formatRelative(isoString) {
    if (!isoString) return '';
    const date = new Date(isoString);
    const now = new Date();
    const diff = (date - now) / 1000 / 60;
    if (diff > 0 && diff < 60) return `in ${Math.round(diff)} min`;
    if (diff >= 60 && diff < 1440) return `in ${Math.round(diff/60)}h`;
    if (diff < 0 && diff > -60) return `${Math.round(-diff)} min ago`;
    if (diff <= -60 && diff > -1440) return `${Math.round(-diff/60)}h ago`;
    return date.toLocaleDateString();
}

function formatTime(isoString) {
    if (!isoString) return '';
    return new Date(isoString).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatDate(isoString) {
    if (!isoString) return '';
    const date = new Date(isoString);
    const today = new Date();
    if (date.toDateString() === today.toDateString()) return 'Today';
    const tomorrow = new Date(today); tomorrow.setDate(tomorrow.getDate() + 1);
    if (date.toDateString() === tomorrow.toDateString()) return 'Tomorrow';
    return date.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
}

function renderIntegrations(status) {
    const html = Object.entries(status).map(([name, info]) => {
        const displayName = name.replace('_', ' ').replace(/\\b\\w/g, l => l.toUpperCase());
        const badge = info.unread_count ? `<span class="integration-badge">${info.unread_count}</span>` : '';
        return `<div class="integration">
            <div class="integration-dot ${info.authenticated ? 'connected' : ''}"></div>
            <span>${displayName}</span>${badge}
            ${info.team ? `<span style="color:#64748b;font-size:0.75rem">(${info.team})</span>` : ''}
        </div>`;
    }).join('');
    document.getElementById('integrations').innerHTML = html;
}

function renderEmails(emails) {
    document.getElementById('email-count').textContent = emails.length;
    if (!emails.length) {
        document.getElementById('emails-list').innerHTML = `<div class="empty-state">
            <div class="empty-state-icon">📭</div><div class="empty-state-text">No emails found</div></div>`;
        return;
    }
    const searchTerm = document.getElementById('email-search').value.toLowerCase();
    let filtered = emails;
    if (currentEmailFilter === 'gmail') filtered = emails.filter(e => e.source === 'gmail');
    else if (currentEmailFilter === 'outlook') filtered = emails.filter(e => e.source === 'outlook');
    else if (currentEmailFilter === 'unread') filtered = emails.filter(e => e.is_unread);
    if (searchTerm) filtered = filtered.filter(e => 
        e.subject.toLowerCase().includes(searchTerm) || 
        e.sender.toLowerCase().includes(searchTerm) ||
        e.preview.toLowerCase().includes(searchTerm));
    
    document.getElementById('emails-list').innerHTML = filtered.map(e => `
        <div class="email-item ${e.is_unread ? 'unread' : ''}">
            <div class="email-source ${e.source}">${e.source === 'gmail' ? '📧' : '📨'}</div>
            <div class="email-content">
                <div class="email-header">
                    <div class="email-subject">${escapeHtml(e.subject)}</div>
                    <div class="email-date">${formatRelative(e.date)}</div>
                </div>
                <div class="email-sender">${escapeHtml(e.sender_name || e.sender)}</div>
                <div class="email-preview">${escapeHtml(e.preview)}</div>
                <div class="email-badges">
                    ${e.has_attachments ? '<span class="badge attachment">📎 Attachment</span>' : ''}
                    ${e.labels?.slice(0,3).map(l => `<span class="badge label">${l}</span>`).join('') || ''}
                </div>
            </div>
        </div>
    `).join('');
}
"""

UNIFIED_DASHBOARD_HTML += """
function renderMeetings(meetings) {
    document.getElementById('meeting-count').textContent = meetings.length;
    if (!meetings.length) {
        document.getElementById('meetings-list').innerHTML = `<div class="empty-state">
            <div class="empty-state-icon">📅</div><div class="empty-state-text">No upcoming meetings</div></div>`;
        return;
    }
    let filtered = meetings;
    const now = new Date();
    const todayEnd = new Date(now); todayEnd.setHours(23, 59, 59);
    if (currentMeetingFilter === 'google') filtered = meetings.filter(m => m.source === 'google');
    else if (currentMeetingFilter === 'outlook') filtered = meetings.filter(m => m.source === 'outlook');
    else if (currentMeetingFilter === 'today') filtered = meetings.filter(m => new Date(m.start) <= todayEnd);
    
    document.getElementById('meetings-list').innerHTML = filtered.map(m => {
        const startDate = new Date(m.start);
        const isSoon = (startDate - now) / 1000 / 60 < 30 && startDate > now;
        return `
        <div class="meeting-item ${isSoon ? 'soon' : ''}">
            <div class="meeting-time">
                <div class="meeting-time-start">${formatTime(m.start)}</div>
                <div class="meeting-time-end">→ ${formatTime(m.end)}</div>
                <div class="meeting-time-date">${formatDate(m.start)}</div>
            </div>
            <div class="meeting-content">
                <div class="meeting-header">
                    <div class="meeting-title">${escapeHtml(m.title)}</div>
                    <span class="meeting-source ${m.source}">${m.source === 'google' ? 'Google' : 'Outlook'}</span>
                </div>
                ${m.location ? `<div class="meeting-location">📍 ${escapeHtml(m.location)}</div>` : ''}
                ${m.attendees?.length ? `<div class="meeting-attendees">👥 ${m.attendees.slice(0,3).join(', ')}${m.attendees.length > 3 ? ` +${m.attendees.length-3} more` : ''}</div>` : ''}
                ${m.join_url ? `<a href="${m.join_url}" target="_blank" class="meeting-join">🎥 Join Meeting</a>` : ''}
            </div>
        </div>`;
    }).join('');
}

function renderSlackMessages(messages) {
    document.getElementById('slack-count').textContent = messages.length;
    // Populate channel filter
    const channels = [...new Set(messages.map(m => m.channel_name))];
    const channelSelect = document.getElementById('channel-filter');
    channelSelect.innerHTML = '<option value="all">All Channels</option>' + 
        channels.map(c => `<option value="${c}">${c}</option>`).join('');
    
    if (!messages.length) {
        document.getElementById('slack-list').innerHTML = `<div class="empty-state">
            <div class="empty-state-icon">💬</div><div class="empty-state-text">No Slack messages</div></div>`;
        return;
    }
    const searchTerm = document.getElementById('slack-search').value.toLowerCase();
    let filtered = messages;
    if (currentChannelFilter !== 'all') filtered = messages.filter(m => m.channel_name === currentChannelFilter);
    if (searchTerm) filtered = filtered.filter(m => 
        m.text.toLowerCase().includes(searchTerm) || 
        (m.user_name && m.user_name.toLowerCase().includes(searchTerm)));
    
    document.getElementById('slack-list').innerHTML = filtered.map(m => `
        <div class="slack-item ${m.reply_count > 0 ? 'has-thread' : ''}">
            <div class="slack-avatar">${(m.user_name || '?')[0].toUpperCase()}</div>
            <div class="slack-content">
                <div class="slack-header">
                    <div>
                        <span class="slack-user">${escapeHtml(m.user_name || 'Unknown')}</span>
                        <span class="slack-channel">${escapeHtml(m.channel_name)}</span>
                    </div>
                    <span class="slack-time">${formatRelative(m.timestamp)}</span>
                </div>
                <div class="slack-text">${escapeHtml(m.text)}</div>
                <div class="slack-meta">
                    ${m.reply_count > 0 ? `<span class="slack-replies">💬 ${m.reply_count} replies</span>` : ''}
                </div>
            </div>
        </div>
    `).join('');
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
"""

UNIFIED_DASHBOARD_HTML += """
function filterEmails(source) {
    currentEmailFilter = source;
    document.querySelectorAll('#tab-emails .filter-btn').forEach(b => b.classList.remove('active'));
    document.querySelector(`#tab-emails .filter-btn[data-source="${source}"]`).classList.add('active');
    renderEmails(dashboardData.emails);
}

function filterMeetings(source) {
    currentMeetingFilter = source;
    document.querySelectorAll('#tab-meetings .filter-btn').forEach(b => b.classList.remove('active'));
    document.querySelector(`#tab-meetings .filter-btn[data-source="${source}"]`).classList.add('active');
    renderMeetings(dashboardData.meetings);
}

function filterSlackChannel() {
    currentChannelFilter = document.getElementById('channel-filter').value;
    renderSlackMessages(dashboardData.messages);
}

function searchEmails() { renderEmails(dashboardData.emails); }
function searchSlack() { renderSlackMessages(dashboardData.messages); }

async function loadData() {
    const btn = document.getElementById('refresh-btn');
    btn.disabled = true;
    btn.textContent = '↻ Loading...';
    
    try {
        const response = await fetch('/api/unified');
        dashboardData = await response.json();
        
        renderIntegrations(dashboardData.status || {});
        renderEmails(dashboardData.emails || []);
        renderMeetings(dashboardData.meetings || []);
        renderSlackMessages(dashboardData.messages || []);
        
        document.getElementById('last-update').textContent = 'Updated: ' + new Date().toLocaleTimeString();
    } catch (error) {
        console.error('Failed to load data:', error);
    } finally {
        btn.disabled = false;
        btn.textContent = '↻ Refresh';
    }
}

// Initial load
loadData();
// Auto-refresh every 2 minutes
setInterval(loadData, 120000);
</script>
</body>
</html>"""


class UnifiedDashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler for unified dashboard."""
    aggregator: UnifiedDataAggregator = None
    
    def log_message(self, format, *args):
        logger.debug(f"{self.address_string()} - {format % args}")
    
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        
        if path in ("/", "/dashboard", "/unified"):
            self._serve_html()
        elif path == "/api/unified":
            self._serve_unified_data()
        elif path == "/api/emails":
            self._serve_emails(parse_qs(parsed.query))
        elif path == "/api/meetings":
            self._serve_meetings(parse_qs(parsed.query))
        elif path == "/api/slack":
            self._serve_slack(parse_qs(parsed.query))
        elif path == "/api/status":
            self._serve_status()
        else:
            self._send_404()
    
    def _serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(UNIFIED_DASHBOARD_HTML.encode())
    
    def _serve_unified_data(self):
        try:
            self._send_json(self.aggregator.get_dashboard_data())
        except Exception as e:
            logger.error(f"Error getting unified data: {e}")
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_emails(self, params: dict):
        try:
            source = params.get("source", ["all"])[0]
            limit = int(params.get("limit", [30])[0])
            unread = params.get("unread", ["false"])[0].lower() == "true"
            emails = self.aggregator.get_emails(source=source, limit=limit, unread_only=unread)
            self._send_json({"emails": [asdict(e) for e in emails]})
        except Exception as e:
            logger.error(f"Error getting emails: {e}")
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_meetings(self, params: dict):
        try:
            source = params.get("source", ["all"])[0]
            hours = int(params.get("hours", [48])[0])
            meetings = self.aggregator.get_meetings(source=source, hours=hours)
            self._send_json({"meetings": [asdict(m) for m in meetings]})
        except Exception as e:
            logger.error(f"Error getting meetings: {e}")
            self._send_json({"error": str(e)}, status=500)
    
    def _serve_slack(self, params: dict):
        try:
            limit = int(params.get("limit", [50])[0])
            channel = params.get("channel", [None])[0]
            messages = self.aggregator.get_slack_messages(limit=limit, channel_id=channel)
            self._send_json({"messages": [asdict(m) for m in messages]})
        except Exception as e:
            logger.error(f"Error getting Slack messages: {e}")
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
        self.wfile.write(json.dumps(data, default=str).encode())
    
    def _send_404(self):
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"error": "Not found"}).encode())


class UnifiedDashboardServer:
    """Enhanced unified dashboard server."""
    
    def __init__(self, credentials_dir: Path, host: str = "127.0.0.1", port: int = 8080):
        self.host = host
        self.port = port
        self.credentials_dir = credentials_dir
        self.aggregator = UnifiedDataAggregator(credentials_dir)
        self._server = None
    
    def start(self, blocking: bool = True):
        """Start the dashboard server."""
        UnifiedDashboardHandler.aggregator = self.aggregator
        self._server = HTTPServer((self.host, self.port), UnifiedDashboardHandler)
        
        logger.info(f"Unified Dashboard running at http://{self.host}:{self.port}")
        print(f"\n🚀 agent_Farabi Unified Dashboard")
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
            logger.info("Unified Dashboard stopped")
            print("\n✅ Dashboard stopped")


def run_unified_dashboard(credentials_dir: Path, host: str = "127.0.0.1", port: int = 8080):
    """Convenience function to run the unified dashboard."""
    server = UnifiedDashboardServer(credentials_dir, host, port)
    server.start(blocking=True)
