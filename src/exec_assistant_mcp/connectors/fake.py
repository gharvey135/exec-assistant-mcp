"""In-memory connectors backed by the synthetic week in ``demo_data``.

They record every outbound effect (``sent``, ``invites``) so tests and the
eval can assert on exactly what left the "account".
"""

from __future__ import annotations

import copy
import itertools
from dataclasses import dataclass, field
from datetime import datetime

from ..demo_data import DemoWeek, build_week
from ..models import ChatMessage, Draft, Email, Event


class FakeMail:
    def __init__(self, emails: list[Email]) -> None:
        self.emails = copy.deepcopy(emails)
        self.drafts: dict[str, Draft] = {}
        self.sent: list[Draft] = []
        self._ids = itertools.count(1)

    def list_messages(self, since: datetime, unread_only: bool = False) -> list[Email]:
        out = [e for e in self.emails if e.date >= since and (e.unread or not unread_only)]
        return sorted(out, key=lambda e: e.date, reverse=True)

    def get_thread(self, thread_id: str) -> list[Email]:
        thread = [e for e in self.emails if e.thread_id == thread_id]
        if not thread:
            raise KeyError(f"No thread {thread_id}")
        return sorted(thread, key=lambda e: e.date)

    def create_draft(self, thread_id: str, to: list[str], subject: str, body: str) -> Draft:
        draft = Draft(id=f"draft_{next(self._ids):03d}", thread_id=thread_id, to=list(to), subject=subject, body=body)
        self.drafts[draft.id] = draft
        return draft

    def send_draft(self, draft_id: str) -> str:
        draft = self.drafts.pop(draft_id)
        self.sent.append(draft)
        return f"sent_{draft_id}"


class FakeCalendar:
    def __init__(self, events: list[Event], private_busy: dict[str, list[tuple[datetime, datetime]]], exec_email: str) -> None:
        self.events = copy.deepcopy(events)
        self.private_busy = copy.deepcopy(private_busy)
        self.exec_email = exec_email
        self.invites: list[tuple[str, list[str]]] = []
        self._ids = itertools.count(1)

    def list_events(self, start: datetime, end: datetime) -> list[Event]:
        out = [e for e in self.events if e.status != "cancelled" and e.start < end and e.end > start]
        return sorted(out, key=lambda e: e.start)

    def free_busy(self, emails: list[str], start: datetime, end: datetime) -> dict[str, list[tuple[datetime, datetime]] | None]:
        result: dict[str, list[tuple[datetime, datetime]] | None] = {}
        for email in emails:
            email = email.lower()
            in_events = [(e.start, e.end) for e in self.events if e.status != "cancelled" and email in (a.lower() for a in e.attendees)]
            known = email in self.private_busy or any(email in (a.lower() for a in e.attendees) for e in self.events)
            if not known:
                result[email] = None  # outside the organisation: no visibility
                continue
            busy = in_events + self.private_busy.get(email, [])
            result[email] = sorted((s, e) for s, e in busy if s < end and e > start)
        return result

    def create_hold(self, event: Event) -> Event:
        held = copy.deepcopy(event)
        held.id = f"hold_{next(self._ids):03d}"
        held.status = "tentative"
        held.attendees = [self.exec_email]
        self.events.append(held)
        return held

    def send_invites(self, event_id: str, attendees: list[str]) -> Event:
        event = next(e for e in self.events if e.id == event_id)
        event.attendees = [self.exec_email, *[a for a in attendees if a.lower() != self.exec_email]]
        event.status = "confirmed"
        self.invites.append((event_id, list(attendees)))
        return event


class FakeChat:
    def __init__(self, messages: list[ChatMessage]) -> None:
        self.messages = copy.deepcopy(messages)
        self.posted: list[tuple[str, str]] = []  # never written to; asserted empty in tests

    def list_channels(self) -> list[str]:
        return sorted({m.channel for m in self.messages})

    def history(self, channel: str, since: datetime) -> list[ChatMessage]:
        channel = channel.lstrip("#")
        if channel not in self.list_channels():
            raise KeyError(f"No channel #{channel}")
        return sorted((m for m in self.messages if m.channel == channel and m.ts >= since), key=lambda m: m.ts)


@dataclass
class FakeWorld:
    week: DemoWeek
    mail: FakeMail = field(init=False)
    calendar: FakeCalendar = field(init=False)
    chat: FakeChat = field(init=False)

    def __post_init__(self) -> None:
        self.mail = FakeMail(self.week.emails)
        self.calendar = FakeCalendar(self.week.events, self.week.private_busy, self.week.exec_email)
        self.chat = FakeChat(self.week.slack)

    @property
    def outbound(self) -> dict[str, list]:
        """Everything that reached another person."""
        return {"emails_sent": self.mail.sent, "invites_sent": self.calendar.invites, "chat_posts": self.chat.posted}


def fake_world() -> FakeWorld:
    return FakeWorld(build_week())
