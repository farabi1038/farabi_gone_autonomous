"""Email tools for managing messages across providers."""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class Email:
    """Represents an email message."""
    id: str
    subject: str
    sender: str
    sender_name: str
    recipients: list[str]
    date: str
    body: str
    body_html: str | None = None
    is_read: bool = False
    is_starred: bool = False
    labels: list[str] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    thread_id: str | None = None
    in_reply_to: str | None = None


@dataclass
class EmailDraft:
    """An email draft."""
    to: list[str]
    subject: str
    body: str
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    reply_to: str | None = None
    attachments: list[str] = field(default_factory=list)


class EmailManager:
    """Unified email management across providers."""
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self._outlook = None
        self._gmail = None
    
    def _get_outlook(self):
        """Get Outlook integration."""
        if self._outlook is None:
            from ..integrations.outlook import OutlookIntegration
            self._outlook = OutlookIntegration(self.credentials_dir)
        return self._outlook
    
    def _get_gmail(self):
        """Get Gmail integration (via Google Calendar for now)."""
        # Gmail would need separate OAuth setup
        return None
    
    async def list_emails(self, folder: str = "inbox", limit: int = 20,
                          unread_only: bool = False, provider: str = "outlook") -> list[Email]:
        """List emails from a folder."""
        emails = []
        
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    messages = outlook.get_emails(folder=folder, limit=limit)
                    for msg in messages:
                        emails.append(Email(
                            id=msg.get("id", ""),
                            subject=msg.get("subject", ""),
                            sender=msg.get("from", {}).get("emailAddress", {}).get("address", ""),
                            sender_name=msg.get("from", {}).get("emailAddress", {}).get("name", ""),
                            recipients=[r.get("emailAddress", {}).get("address", "") 
                                       for r in msg.get("toRecipients", [])],
                            date=msg.get("receivedDateTime", ""),
                            body=msg.get("body", {}).get("content", ""),
                            is_read=msg.get("isRead", False),
                        ))
                except Exception as e:
                    logger.error(f"Failed to list Outlook emails: {e}")
        
        if unread_only:
            emails = [e for e in emails if not e.is_read]
        
        return emails

    async def get_email(self, email_id: str, provider: str = "outlook") -> Email | None:
        """Get a specific email by ID."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    msg = outlook.get_email(email_id)
                    if msg:
                        return Email(
                            id=msg.get("id", ""),
                            subject=msg.get("subject", ""),
                            sender=msg.get("from", {}).get("emailAddress", {}).get("address", ""),
                            sender_name=msg.get("from", {}).get("emailAddress", {}).get("name", ""),
                            recipients=[r.get("emailAddress", {}).get("address", "") 
                                       for r in msg.get("toRecipients", [])],
                            date=msg.get("receivedDateTime", ""),
                            body=msg.get("body", {}).get("content", ""),
                            body_html=msg.get("body", {}).get("content", "") if msg.get("body", {}).get("contentType") == "html" else None,
                            is_read=msg.get("isRead", False),
                            attachments=[{"name": a.get("name"), "size": a.get("size")} 
                                        for a in msg.get("attachments", [])],
                        )
                except Exception as e:
                    logger.error(f"Failed to get email: {e}")
        return None
    
    async def search_emails(self, query: str, limit: int = 20,
                            provider: str = "outlook") -> list[Email]:
        """Search emails by query."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    messages = outlook.search_emails(query, limit=limit)
                    return [Email(
                        id=msg.get("id", ""),
                        subject=msg.get("subject", ""),
                        sender=msg.get("from", {}).get("emailAddress", {}).get("address", ""),
                        sender_name=msg.get("from", {}).get("emailAddress", {}).get("name", ""),
                        recipients=[],
                        date=msg.get("receivedDateTime", ""),
                        body=msg.get("bodyPreview", ""),
                        is_read=msg.get("isRead", False),
                    ) for msg in messages]
                except Exception as e:
                    logger.error(f"Failed to search emails: {e}")
        return []
    
    async def send_email(self, draft: EmailDraft, provider: str = "outlook") -> bool:
        """Send an email."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    return outlook.send_email(
                        to=draft.to,
                        subject=draft.subject,
                        body=draft.body,
                        cc=draft.cc,
                        bcc=draft.bcc,
                    )
                except Exception as e:
                    logger.error(f"Failed to send email: {e}")
        return False
    
    async def reply_to_email(self, email_id: str, body: str,
                             reply_all: bool = False, provider: str = "outlook") -> bool:
        """Reply to an email."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    return outlook.reply_to_email(email_id, body, reply_all=reply_all)
                except Exception as e:
                    logger.error(f"Failed to reply to email: {e}")
        return False
    
    async def mark_as_read(self, email_id: str, provider: str = "outlook") -> bool:
        """Mark an email as read."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    return outlook.mark_as_read(email_id)
                except Exception as e:
                    logger.error(f"Failed to mark email as read: {e}")
        return False
    
    async def move_email(self, email_id: str, folder: str,
                         provider: str = "outlook") -> bool:
        """Move an email to a folder."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    return outlook.move_email(email_id, folder)
                except Exception as e:
                    logger.error(f"Failed to move email: {e}")
        return False
    
    async def delete_email(self, email_id: str, provider: str = "outlook") -> bool:
        """Delete an email."""
        if provider == "outlook":
            outlook = self._get_outlook()
            if outlook and outlook.is_authenticated():
                try:
                    return outlook.delete_email(email_id)
                except Exception as e:
                    logger.error(f"Failed to delete email: {e}")
        return False
    
    def summarize_inbox(self, emails: list[Email]) -> dict:
        """Generate a summary of inbox emails."""
        total = len(emails)
        unread = sum(1 for e in emails if not e.is_read)
        
        # Group by sender
        by_sender = {}
        for email in emails:
            sender = email.sender_name or email.sender
            by_sender[sender] = by_sender.get(sender, 0) + 1
        
        top_senders = sorted(by_sender.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            "total": total,
            "unread": unread,
            "top_senders": [{"name": s[0], "count": s[1]} for s in top_senders],
            "recent": [{"subject": e.subject, "from": e.sender_name or e.sender, "date": e.date}
                      for e in emails[:5]],
        }
