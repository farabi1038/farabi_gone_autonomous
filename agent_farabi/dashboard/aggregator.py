"""Data aggregator for unified dashboard view."""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class UnifiedEvent:
    """Unified event representation across platforms."""
    id: str
    source: str
    type: str
    title: str
    timestamp: datetime
    end_time: datetime | None = None
    description: str | None = None
    participants: list[str] = field(default_factory=list)
    location: str | None = None
    url: str | None = None
    is_unread: bool = False
    raw_data: dict = field(default_factory=dict)


class DataAggregator:
    """Aggregates data from multiple integrations into unified view."""
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self._google_cal = None
        self._outlook = None
        self._slack = None
    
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
        status = {}
        gcal = self._get_google_calendar()
        if gcal:
            status["google_calendar"] = {
                "configured": gcal.is_configured(),
                "authenticated": gcal.is_authenticated() if gcal.is_configured() else False,
            }
        outlook = self._get_outlook()
        if outlook:
            status["outlook"] = {
                "configured": outlook.is_configured(),
                "authenticated": outlook.is_authenticated() if outlook.is_configured() else False,
            }
        slack = self._get_slack()
        if slack:
            status["slack"] = {"configured": slack.is_configured(), "authenticated": False}
            if slack.is_configured():
                try:
                    result = slack.test_connection()
                    status["slack"]["authenticated"] = result.get("ok", False)
                    status["slack"]["team"] = result.get("team")
                except Exception:
                    pass
        return status
    
    def get_upcoming_meetings(self, hours: int = 24) -> list[UnifiedEvent]:
        events = []
        now = datetime.utcnow()
        end = now + timedelta(hours=hours)
        
        gcal = self._get_google_calendar()
        if gcal and gcal.is_configured():
            try:
                if gcal.is_authenticated():
                    for event in gcal.get_events(time_min=now, time_max=end):
                        events.append(UnifiedEvent(
                            id=f"gcal_{event['id']}", source="google", type="meeting",
                            title=event["summary"],
                            timestamp=datetime.fromisoformat(event["start"].replace("Z", "+00:00")),
                            end_time=datetime.fromisoformat(event["end"].replace("Z", "+00:00")) if event.get("end") else None,
                            description=event.get("description"), participants=event.get("attendees", []),
                            location=event.get("location"), raw_data=event,
                        ))
            except Exception as e:
                logger.error(f"Error fetching Google Calendar events: {e}")
        
        outlook = self._get_outlook()
        if outlook and outlook.is_configured():
            try:
                if outlook.is_authenticated():
                    for event in outlook.get_events(start=now, end=end):
                        events.append(UnifiedEvent(
                            id=f"outlook_{event['id']}", source="outlook", type="meeting",
                            title=event["subject"],
                            timestamp=datetime.fromisoformat(event["start"]) if event.get("start") else now,
                            end_time=datetime.fromisoformat(event["end"]) if event.get("end") else None,
                            description=event.get("body"), participants=event.get("attendees", []),
                            location=event.get("location"), url=event.get("online_meeting_url"), raw_data=event,
                        ))
            except Exception as e:
                logger.error(f"Error fetching Outlook events: {e}")
        
        events.sort(key=lambda e: e.timestamp)
        return events
    
    def get_recent_emails(self, limit: int = 25) -> list[UnifiedEvent]:
        events = []
        outlook = self._get_outlook()
        if outlook and outlook.is_configured():
            try:
                if outlook.is_authenticated():
                    for email in outlook.get_emails(max_results=limit):
                        events.append(UnifiedEvent(
                            id=f"email_{email['id']}", source="outlook", type="email",
                            title=email["subject"] or "(No subject)",
                            timestamp=datetime.fromisoformat(email["received"]) if email.get("received") else datetime.utcnow(),
                            description=email.get("preview"),
                            participants=[email.get("from")] if email.get("from") else [],
                            is_unread=not email.get("is_read", True), raw_data=email,
                        ))
            except Exception as e:
                logger.error(f"Error fetching emails: {e}")
        return events
    
    def get_recent_messages(self, limit: int = 50) -> list[UnifiedEvent]:
        events = []
        slack = self._get_slack()
        if slack and slack.is_configured():
            try:
                result = slack.test_connection()
                if result.get("ok"):
                    channels = slack.list_channels()
                    for channel in channels[:5]:
                        if channel.get("is_member"):
                            messages = slack.get_messages(channel["id"], limit=10)
                            for msg in messages:
                                if msg.get("text"):
                                    events.append(UnifiedEvent(
                                        id=f"slack_{channel['id']}_{msg['ts']}", source="slack", type="message",
                                        title=f"#{channel['name']}",
                                        timestamp=datetime.fromtimestamp(float(msg["ts"])),
                                        description=msg["text"][:200],
                                        participants=[msg.get("user")] if msg.get("user") else [],
                                        raw_data=msg,
                                    ))
            except Exception as e:
                logger.error(f"Error fetching Slack messages: {e}")
        events.sort(key=lambda e: e.timestamp, reverse=True)
        return events[:limit]
    
    def get_dashboard_data(self) -> dict:
        return {
            "status": self.get_integration_status(),
            "meetings": [{"id": e.id, "source": e.source, "title": e.title, "start": e.timestamp.isoformat(),
                          "end": e.end_time.isoformat() if e.end_time else None, "location": e.location,
                          "participants": e.participants, "url": e.url} for e in self.get_upcoming_meetings(48)],
            "emails": [{"id": e.id, "subject": e.title, "from": e.participants[0] if e.participants else None,
                        "received": e.timestamp.isoformat(), "preview": e.description, "is_unread": e.is_unread}
                       for e in self.get_recent_emails(25)],
            "messages": [{"id": e.id, "channel": e.title, "text": e.description, "timestamp": e.timestamp.isoformat(),
                          "user": e.participants[0] if e.participants else None} for e in self.get_recent_messages(50)],
            "timestamp": datetime.utcnow().isoformat(),
        }
