"""Google Calendar integration using OAuth2."""

import logging
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    logger.warning("Google API libraries not installed. Run: pip install google-api-python-client google-auth-oauthlib")

SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]


class GoogleCalendarIntegration:
    """Secure Google Calendar integration with OAuth2."""
    
    def __init__(self, credentials_dir: Path):
        if not GOOGLE_AVAILABLE:
            raise ImportError("Google API libraries required. Install with: pip install google-api-python-client google-auth-oauthlib")
        self.credentials_dir = credentials_dir
        self.credentials_dir.mkdir(parents=True, exist_ok=True)
        self.token_path = credentials_dir / "google_token.json"
        self.credentials_path = credentials_dir / "google_credentials.json"
        self._service = None
    
    def is_configured(self) -> bool:
        return self.credentials_path.exists()
    
    def is_authenticated(self) -> bool:
        if not self.token_path.exists():
            return False
        try:
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            return creds and creds.valid
        except Exception:
            return False
    
    def authenticate(self) -> bool:
        creds = None
        if self.token_path.exists():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not self.credentials_path.exists():
                    raise FileNotFoundError(f"Google credentials not found at {self.credentials_path}")
                flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_path), SCOPES)
                creds = flow.run_local_server(port=0)
            self.token_path.write_text(creds.to_json())
        self._service = build("calendar", "v3", credentials=creds)
        return True
    
    @property
    def service(self):
        if not self._service:
            self.authenticate()
        return self._service
    
    def list_calendars(self) -> list[dict]:
        result = self.service.calendarList().list().execute()
        return [{"id": cal["id"], "name": cal.get("summary", ""), "primary": cal.get("primary", False)}
                for cal in result.get("items", [])]
    
    def get_events(self, calendar_id: str = "primary", time_min: datetime | None = None,
                   time_max: datetime | None = None, max_results: int = 50) -> list[dict]:
        if not time_min:
            time_min = datetime.utcnow()
        if not time_max:
            time_max = time_min + timedelta(days=7)
        events_result = self.service.events().list(
            calendarId=calendar_id, timeMin=time_min.isoformat() + "Z",
            timeMax=time_max.isoformat() + "Z", maxResults=max_results,
            singleEvents=True, orderBy="startTime",
        ).execute()
        events = []
        for event in events_result.get("items", []):
            start = event["start"].get("dateTime", event["start"].get("date"))
            end = event["end"].get("dateTime", event["end"].get("date"))
            events.append({
                "id": event["id"], "summary": event.get("summary", "(No title)"),
                "start": start, "end": end, "location": event.get("location"),
                "description": event.get("description"),
                "attendees": [a.get("email") for a in event.get("attendees", [])],
            })
        return events
    
    def create_event(self, summary: str, start: datetime, end: datetime, calendar_id: str = "primary",
                     description: str | None = None, location: str | None = None,
                     attendees: list[str] | None = None) -> dict:
        event = {"summary": summary, "start": {"dateTime": start.isoformat(), "timeZone": "UTC"},
                 "end": {"dateTime": end.isoformat(), "timeZone": "UTC"}}
        if description:
            event["description"] = description
        if location:
            event["location"] = location
        if attendees:
            event["attendees"] = [{"email": email} for email in attendees]
        result = self.service.events().insert(
            calendarId=calendar_id, body=event, sendUpdates="all" if attendees else "none",
        ).execute()
        return {"id": result["id"], "link": result.get("htmlLink")}
    
    def delete_event(self, event_id: str, calendar_id: str = "primary") -> bool:
        self.service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
        return True
    
    def get_upcoming_meetings(self, hours: int = 24) -> list[dict]:
        now = datetime.utcnow()
        return self.get_events(time_min=now, time_max=now + timedelta(hours=hours))
