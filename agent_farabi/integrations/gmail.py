"""Gmail integration using Google API."""

import base64
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class GmailMessage:
    """A Gmail message."""
    id: str
    thread_id: str
    subject: str
    sender: str
    sender_name: str
    recipients: list[str]
    date: str
    snippet: str
    body: str = ""
    labels: list[str] = field(default_factory=list)
    is_unread: bool = False
    attachments: list[dict] = field(default_factory=list)


class GmailIntegration:
    """Gmail integration using Google API."""
    
    SCOPES = [
        "https://www.googleapis.com/auth/gmail.readonly",
    ]
    
    def __init__(self, credentials_dir: Path):
        self.credentials_dir = credentials_dir
        self.credentials_dir.mkdir(parents=True, exist_ok=True)
        self._service = None
        self._creds = None
    
    def authenticate(self) -> bool:
        """Authenticate with Gmail API."""
        try:
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build
            
            token_file = self.credentials_dir / "gmail_token.json"
            creds_file = self.credentials_dir / "google_credentials.json"
            
            if token_file.exists():
                self._creds = Credentials.from_authorized_user_file(str(token_file), self.SCOPES)
            
            if not self._creds or not self._creds.valid:
                if self._creds and self._creds.expired and self._creds.refresh_token:
                    self._creds.refresh(Request())
                else:
                    if not creds_file.exists():
                        logger.error("Google credentials file not found")
                        return False
                    
                    flow = InstalledAppFlow.from_client_secrets_file(str(creds_file), self.SCOPES)
                    self._creds = flow.run_local_server(port=0)
                
                token_file.write_text(self._creds.to_json())
            
            self._service = build("gmail", "v1", credentials=self._creds)
            logger.info("Gmail authentication successful")
            return True
            
        except ImportError:
            logger.error("Google API libraries not installed")
            return False
        except Exception as e:
            logger.error(f"Gmail authentication failed: {e}")
            return False
    
    def is_authenticated(self) -> bool:
        """Check if authenticated."""
        return self._service is not None
    
    def list_messages(self, query: str = None, label: str = "INBOX",
                      max_results: int = 20) -> list[GmailMessage]:
        """List messages from Gmail."""
        if not self._service:
            return []
        
        try:
            q = query or ""
            if label:
                q = f"in:{label} {q}".strip()
            
            results = self._service.users().messages().list(
                userId="me",
                q=q,
                maxResults=max_results,
            ).execute()
            
            messages = []
            for msg_ref in results.get("messages", []):
                msg = self._get_message(msg_ref["id"])
                if msg:
                    messages.append(msg)
            
            return messages
            
        except Exception as e:
            logger.error(f"Failed to list messages: {e}")
            return []
    
    def _get_message(self, msg_id: str) -> GmailMessage | None:
        """Get a single message by ID."""
        try:
            msg = self._service.users().messages().get(
                userId="me",
                id=msg_id,
                format="full",
            ).execute()
            
            headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
            
            # Parse sender
            sender_full = headers.get("from", "")
            sender_name = ""
            sender_email = sender_full
            if "<" in sender_full:
                parts = sender_full.split("<")
                sender_name = parts[0].strip().strip('"')
                sender_email = parts[1].rstrip(">")
            
            # Get body
            body = self._extract_body(msg.get("payload", {}))
            
            # Get attachments
            attachments = self._extract_attachments(msg.get("payload", {}))
            
            return GmailMessage(
                id=msg["id"],
                thread_id=msg["threadId"],
                subject=headers.get("subject", ""),
                sender=sender_email,
                sender_name=sender_name,
                recipients=headers.get("to", "").split(","),
                date=headers.get("date", ""),
                snippet=msg.get("snippet", ""),
                body=body,
                labels=msg.get("labelIds", []),
                is_unread="UNREAD" in msg.get("labelIds", []),
                attachments=attachments,
            )
            
        except Exception as e:
            logger.error(f"Failed to get message: {e}")
            return None

    def _extract_body(self, payload: dict) -> str:
        """Extract body from message payload."""
        body = ""
        
        if "body" in payload and payload["body"].get("data"):
            body = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
        
        if "parts" in payload:
            for part in payload["parts"]:
                mime_type = part.get("mimeType", "")
                if mime_type == "text/plain" and part.get("body", {}).get("data"):
                    body = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
                    break
                elif mime_type == "text/html" and not body and part.get("body", {}).get("data"):
                    body = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
                elif "parts" in part:
                    body = self._extract_body(part)
                    if body:
                        break
        
        return body
    
    def _extract_attachments(self, payload: dict) -> list[dict]:
        """Extract attachment info from message payload."""
        attachments = []
        
        if "parts" in payload:
            for part in payload["parts"]:
                if part.get("filename"):
                    attachments.append({
                        "filename": part["filename"],
                        "mime_type": part.get("mimeType", ""),
                        "size": part.get("body", {}).get("size", 0),
                        "attachment_id": part.get("body", {}).get("attachmentId"),
                    })
                if "parts" in part:
                    attachments.extend(self._extract_attachments(part))
        
        return attachments
    
    def get_message(self, msg_id: str) -> GmailMessage | None:
        """Get a specific message."""
        return self._get_message(msg_id)
    
    def send_message(self, to: list[str], subject: str, body: str,
                     cc: list[str] = None, bcc: list[str] = None,
                     html: bool = False) -> bool:
        """Send an email."""
        if not self._service:
            return False
        
        try:
            message = MIMEMultipart() if html else MIMEText(body)
            message["to"] = ", ".join(to)
            message["subject"] = subject
            
            if cc:
                message["cc"] = ", ".join(cc)
            if bcc:
                message["bcc"] = ", ".join(bcc)
            
            if html:
                message.attach(MIMEText(body, "html"))
            
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            
            self._service.users().messages().send(
                userId="me",
                body={"raw": raw},
            ).execute()
            
            logger.info(f"Sent email to {to}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return False
    
    def reply(self, msg_id: str, body: str, reply_all: bool = False) -> bool:
        """Reply to a message."""
        if not self._service:
            return False
        
        try:
            original = self._get_message(msg_id)
            if not original:
                return False
            
            recipients = [original.sender]
            if reply_all:
                recipients.extend(original.recipients)
            
            subject = original.subject
            if not subject.lower().startswith("re:"):
                subject = f"Re: {subject}"
            
            message = MIMEText(body)
            message["to"] = ", ".join(recipients)
            message["subject"] = subject
            message["In-Reply-To"] = msg_id
            message["References"] = msg_id
            
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            
            self._service.users().messages().send(
                userId="me",
                body={"raw": raw, "threadId": original.thread_id},
            ).execute()
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to reply: {e}")
            return False
    
    def mark_as_read(self, msg_id: str) -> bool:
        """Mark a message as read."""
        if not self._service:
            return False
        
        try:
            self._service.users().messages().modify(
                userId="me",
                id=msg_id,
                body={"removeLabelIds": ["UNREAD"]},
            ).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to mark as read: {e}")
            return False
    
    def mark_as_unread(self, msg_id: str) -> bool:
        """Mark a message as unread."""
        if not self._service:
            return False
        
        try:
            self._service.users().messages().modify(
                userId="me",
                id=msg_id,
                body={"addLabelIds": ["UNREAD"]},
            ).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to mark as unread: {e}")
            return False
    
    def archive(self, msg_id: str) -> bool:
        """Archive a message."""
        if not self._service:
            return False
        
        try:
            self._service.users().messages().modify(
                userId="me",
                id=msg_id,
                body={"removeLabelIds": ["INBOX"]},
            ).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to archive: {e}")
            return False
    
    def trash(self, msg_id: str) -> bool:
        """Move a message to trash."""
        if not self._service:
            return False
        
        try:
            self._service.users().messages().trash(userId="me", id=msg_id).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to trash: {e}")
            return False
    
    def add_label(self, msg_id: str, label: str) -> bool:
        """Add a label to a message."""
        if not self._service:
            return False
        
        try:
            self._service.users().messages().modify(
                userId="me",
                id=msg_id,
                body={"addLabelIds": [label]},
            ).execute()
            return True
        except Exception as e:
            logger.error(f"Failed to add label: {e}")
            return False
    
    def list_labels(self) -> list[dict]:
        """List all labels."""
        if not self._service:
            return []
        
        try:
            results = self._service.users().labels().list(userId="me").execute()
            return [{"id": l["id"], "name": l["name"]} for l in results.get("labels", [])]
        except Exception as e:
            logger.error(f"Failed to list labels: {e}")
            return []
    
    def search(self, query: str, max_results: int = 20) -> list[GmailMessage]:
        """Search messages."""
        return self.list_messages(query=query, label=None, max_results=max_results)
    
    def get_unread_count(self) -> int:
        """Get count of unread messages."""
        if not self._service:
            return 0
        
        try:
            results = self._service.users().messages().list(
                userId="me",
                q="is:unread",
                maxResults=1,
            ).execute()
            return results.get("resultSizeEstimate", 0)
        except Exception:
            return 0
