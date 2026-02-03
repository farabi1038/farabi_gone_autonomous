"""Microsoft Outlook/Graph API integration for calendar and email."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    from O365 import Account
    from O365.utils import FileSystemTokenBackend
    O365_AVAILABLE = True
except ImportError:
    O365_AVAILABLE = False
    logger.warning("O365 library not installed. Run: pip install O365")


class OutlookIntegration:
    """Microsoft Outlook integration using O365 library (Graph API)."""
    
    SCOPES = ["offline_access", "Calendars.ReadWrite", "Mail.ReadWrite", "Mail.Send"]
    
    def __init__(self, credentials_dir: Path):
        if not O365_AVAILABLE:
            raise ImportError("O365 library required. Install with: pip install O365")
        self.credentials_dir = credentials_dir
        self.credentials_dir.mkdir(parents=True, exist_ok=True)
        self.token_path = credentials_dir / "outlook_token.json"
        self.config_path = credentials_dir / "outlook_config.json"
        self._account = None
    
    def is_configured(self) -> bool:
        return self.config_path.exists()
    
    def configure(self, client_id: str, client_secret: str, tenant_id: str = "common") -> None:
        config = {"client_id": client_id, "client_secret": client_secret, "tenant_id": tenant_id}
        self.config_path.write_text(json.dumps(config))
        logger.info("Outlook credentials saved")
    
    def _load_config(self) -> dict:
        if not self.config_path.exists():
            raise FileNotFoundError("Outlook not configured. Register an app in Azure AD and call configure().")
        return json.loads(self.config_path.read_text())
    
    def is_authenticated(self) -> bool:
        try:
            account = self._get_account()
            return account.is_authenticated
        except Exception:
            return False
    
    def _get_account(self):
        if self._account:
            return self._account
        config = self._load_config()
        credentials = (config["client_id"], config["client_secret"])
        self._account = Account(
            credentials, auth_flow_type="authorization", tenant_id=config.get("tenant_id", "common"),
            token_backend=FileSystemTokenBackend(token_path=str(self.credentials_dir), token_filename="outlook_token.json"),
        )
        return self._account
    
    def authenticate(self, redirect_uri: str = "http://localhost:8000/callback") -> str:
        account = self._get_account()
        if account.is_authenticated:
            return "Already authenticated"
        url, _ = account.con.get_authorization_url(requested_scopes=self.SCOPES, redirect_uri=redirect_uri)
        return url
    
    def complete_auth(self, auth_response_url: str) -> bool:
        account = self._get_account()
        return account.con.request_token(auth_response_url)
    
    def get_calendars(self) -> list[dict]:
        account = self._get_account()
        schedule = account.schedule()
        return [{"id": cal.calendar_id, "name": cal.name, "is_default": cal.is_default}
                for cal in schedule.list_calendars()]
    
    def get_events(self, start: datetime | None = None, end: datetime | None = None,
                   calendar_name: str | None = None, max_results: int = 50) -> list[dict]:
        account = self._get_account()
        schedule = account.schedule()
        calendar = schedule.get_calendar(calendar_name=calendar_name) if calendar_name else schedule.get_default_calendar()
        if not start:
            start = datetime.now()
        if not end:
            end = start + timedelta(days=7)
        query = calendar.new_query("start").greater_equal(start)
        query.chain("and").on_attribute("end").less_equal(end)
        events = []
        for event in calendar.get_events(limit=max_results, query=query):
            events.append({
                "id": event.object_id, "subject": event.subject,
                "start": event.start.isoformat() if event.start else None,
                "end": event.end.isoformat() if event.end else None,
                "location": event.location.get("displayName") if event.location else None,
                "body": event.body, "attendees": [a.address for a in event.attendees] if event.attendees else [],
                "is_online_meeting": event.is_online_meeting, "online_meeting_url": event.online_meeting_url,
            })
        return events
    
    def create_event(self, subject: str, start: datetime, end: datetime, body: str | None = None,
                     location: str | None = None, attendees: list[str] | None = None,
                     is_online_meeting: bool = False) -> dict:
        account = self._get_account()
        schedule = account.schedule()
        calendar = schedule.get_default_calendar()
        event = calendar.new_event()
        event.subject = subject
        event.start = start
        event.end = end
        if body:
            event.body = body
        if location:
            event.location = location
        if attendees:
            for email in attendees:
                event.attendees.add(email)
        if is_online_meeting:
            event.is_online_meeting = True
        event.save()
        return {"id": event.object_id, "subject": event.subject}
    
    def delete_event(self, event_id: str) -> bool:
        account = self._get_account()
        schedule = account.schedule()
        calendar = schedule.get_default_calendar()
        event = calendar.get_event(event_id)
        if event:
            event.delete()
            return True
        return False
    
    def get_emails(self, folder: str = "inbox", unread_only: bool = False, max_results: int = 25) -> list[dict]:
        account = self._get_account()
        mailbox = account.mailbox()
        mail_folder = mailbox.inbox_folder() if folder.lower() == "inbox" else mailbox.get_folder(folder_name=folder)
        query = mail_folder.new_query().on_attribute("isRead").equals(False) if unread_only else None
        emails = []
        for message in mail_folder.get_messages(limit=max_results, query=query):
            emails.append({
                "id": message.object_id, "subject": message.subject,
                "from": message.sender.address if message.sender else None,
                "to": [r.address for r in message.to] if message.to else [],
                "received": message.received.isoformat() if message.received else None,
                "is_read": message.is_read, "has_attachments": message.has_attachments,
                "preview": message.body_preview,
            })
        return emails
    
    def send_email(self, to: list[str], subject: str, body: str, cc: list[str] | None = None,
                   attachments: list[Path] | None = None) -> bool:
        account = self._get_account()
        mailbox = account.mailbox()
        message = mailbox.new_message()
        message.to.add(to)
        message.subject = subject
        message.body = body
        if cc:
            message.cc.add(cc)
        if attachments:
            for attachment_path in attachments:
                message.attachments.add(str(attachment_path))
        message.send()
        return True
    
    def get_unread_count(self) -> int:
        account = self._get_account()
        mailbox = account.mailbox()
        inbox = mailbox.inbox_folder()
        return inbox.unread_count
