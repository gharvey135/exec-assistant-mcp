"""Gmail and Google Calendar connectors (google-api-python-client).

The classes take an already-built API service object so they can be tested
with a stub. ``build_services`` runs the OAuth installed-app flow once and
keeps the refresh token in the token store, never in the repo.
"""

from __future__ import annotations

import base64
import os
from datetime import datetime
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from typing import Any

from ..models import Draft, Email, Event
from .tokens import default_store

# Least privilege. No gmail.modify (no archive/label/delete), no gmail.send
# (sending is only possible for drafts we created, via gmail.compose), no full
# calendar scope (events + free/busy only).
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.freebusy",
]
TOKEN_KEY = "google-oauth-token"


def build_services() -> tuple[Any, Any]:  # pragma: no cover - needs real credentials
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    store = default_store()
    raw = store.load(TOKEN_KEY)
    creds = Credentials.from_authorized_user_info(__import__("json").loads(raw), SCOPES) if raw else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(os.environ["GOOGLE_CLIENT_SECRETS"], SCOPES)
        creds = flow.run_local_server(port=0)
    store.save(TOKEN_KEY, creds.to_json())
    return build("gmail", "v1", credentials=creds), build("calendar", "v3", credentials=creds)


def _header(headers: list[dict[str, str]], name: str) -> str:
    return next((h["value"] for h in headers if h["name"].lower() == name.lower()), "")


def _plain_body(payload: dict[str, Any]) -> str:
    if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", "replace")
    for part in payload.get("parts", []) or []:
        text = _plain_body(part)
        if text:
            return text
    return ""


def parse_gmail_message(msg: dict[str, Any]) -> Email:
    headers = msg["payload"].get("headers", [])
    name, sender = parseaddr(_header(headers, "From"))
    return Email(
        id=msg["id"],
        thread_id=msg["threadId"],
        sender=sender.lower(),
        sender_name=name,
        to=[a.lower() for _, a in getaddresses([_header(headers, "To")]) if a],
        cc=[a.lower() for _, a in getaddresses([_header(headers, "Cc")]) if a],
        subject=_header(headers, "Subject"),
        body=_plain_body(msg["payload"]) or msg.get("snippet", ""),
        date=parsedate_to_datetime(_header(headers, "Date")),
        unread="UNREAD" in msg.get("labelIds", []),
        list_unsubscribe=bool(_header(headers, "List-Unsubscribe")),
    )


class GmailConnector:
    def __init__(self, service: Any, exec_email: str) -> None:
        self.service = service
        self.exec_email = exec_email

    def list_messages(self, since: datetime, unread_only: bool = False) -> list[Email]:
        query = f"after:{int(since.timestamp())} -in:chats" + (" is:unread" if unread_only else "")
        users = self.service.users()
        ids: list[str] = []
        request = users.messages().list(userId="me", q=query, maxResults=100)
        while request is not None and len(ids) < 300:
            response = request.execute()
            ids += [m["id"] for m in response.get("messages", [])]
            request = users.messages().list_next(request, response)
        out = [parse_gmail_message(users.messages().get(userId="me", id=i, format="full").execute()) for i in ids]
        return sorted(out, key=lambda e: e.date, reverse=True)

    def get_thread(self, thread_id: str) -> list[Email]:
        thread = self.service.users().threads().get(userId="me", id=thread_id, format="full").execute()
        return sorted((parse_gmail_message(m) for m in thread["messages"]), key=lambda e: e.date)

    def create_draft(self, thread_id: str, to: list[str], subject: str, body: str) -> Draft:
        last = self.get_thread(thread_id)[-1]
        mime = EmailMessage()
        mime["To"] = ", ".join(to)
        mime["From"] = self.exec_email
        mime["Subject"] = subject
        raw_last = self.service.users().messages().get(userId="me", id=last.id, format="metadata",
                                                       metadataHeaders=["Message-ID"]).execute()
        message_id = _header(raw_last["payload"].get("headers", []), "Message-ID")
        if message_id:
            mime["In-Reply-To"] = message_id
            mime["References"] = message_id
        mime.set_content(body)
        raw = base64.urlsafe_b64encode(mime.as_bytes()).decode()
        created = self.service.users().drafts().create(
            userId="me", body={"message": {"raw": raw, "threadId": thread_id}}
        ).execute()
        return Draft(id=created["id"], thread_id=thread_id, to=list(to), subject=subject, body=body)

    def send_draft(self, draft_id: str) -> str:
        sent = self.service.users().drafts().send(userId="me", body={"id": draft_id}).execute()
        return sent["id"]


def _event_from_api(item: dict[str, Any]) -> Event:
    start = item["start"].get("dateTime") or item["start"]["date"] + "T00:00:00+00:00"
    end = item["end"].get("dateTime") or item["end"]["date"] + "T00:00:00+00:00"
    return Event(
        id=item["id"],
        title=item.get("summary", "(no title)"),
        start=datetime.fromisoformat(start),
        end=datetime.fromisoformat(end),
        attendees=[a["email"].lower() for a in item.get("attendees", [])],
        organizer=item.get("organizer", {}).get("email", ""),
        status=item.get("status", "confirmed"),
        description=item.get("description", ""),
    )


class GoogleCalendarConnector:
    def __init__(self, service: Any, exec_email: str) -> None:
        self.service = service
        self.exec_email = exec_email

    def list_events(self, start: datetime, end: datetime) -> list[Event]:
        response = self.service.events().list(
            calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=250,
        ).execute()
        return [_event_from_api(i) for i in response.get("items", []) if i.get("status") != "cancelled"]

    def free_busy(self, emails: list[str], start: datetime, end: datetime) -> dict[str, list[tuple[datetime, datetime]] | None]:
        response = self.service.freebusy().query(body={
            "timeMin": start.isoformat(), "timeMax": end.isoformat(), "items": [{"id": e} for e in emails],
        }).execute()
        out: dict[str, list[tuple[datetime, datetime]] | None] = {}
        for email in emails:
            cal = response.get("calendars", {}).get(email, {})
            if cal.get("errors"):
                out[email] = None  # notFound / no access: we cannot see this person's calendar
            else:
                out[email] = [(datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])) for b in cal.get("busy", [])]
        return out

    def create_hold(self, event: Event) -> Event:
        description = event.description
        if event.proposed_attendees:
            description = (description + "\n\n" if description else "") + "Proposed attendees (not invited): " + ", ".join(event.proposed_attendees)
        body = {
            "summary": event.title,
            "description": description,
            "start": {"dateTime": event.start.isoformat()},
            "end": {"dateTime": event.end.isoformat()},
            "status": "tentative",
            "transparency": "opaque",
        }
        created = self.service.events().insert(calendarId="primary", body=body, sendUpdates="none").execute()
        return _event_from_api(created)

    def send_invites(self, event_id: str, attendees: list[str]) -> Event:
        body = {"attendees": [{"email": a} for a in attendees], "status": "confirmed"}
        updated = self.service.events().patch(calendarId="primary", eventId=event_id, body=body, sendUpdates="all").execute()
        return _event_from_api(updated)
