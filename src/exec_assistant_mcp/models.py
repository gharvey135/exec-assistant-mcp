"""Plain data types shared by connectors and tools.

Connectors translate each provider's API shape into these types, so the tool
layer never sees a Gmail payload or a Slack event directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time


@dataclass(frozen=True)
class Person:
    email: str
    name: str
    tz: str = "America/New_York"
    work_start: time = time(9, 0)
    work_end: time = time(17, 0)
    assumed: bool = False  # True when we had no directory entry and used defaults

    @property
    def first_name(self) -> str:
        return self.name.split()[0] if self.name else self.email.split("@")[0]


@dataclass
class Email:
    id: str
    thread_id: str
    sender: str
    to: list[str]
    subject: str
    body: str
    date: datetime
    cc: list[str] = field(default_factory=list)
    unread: bool = True
    list_unsubscribe: bool = False
    sender_name: str = ""

    @property
    def participants(self) -> set[str]:
        return {self.sender.lower(), *(a.lower() for a in self.to), *(a.lower() for a in self.cc)}


@dataclass
class Event:
    id: str
    title: str
    start: datetime
    end: datetime
    attendees: list[str] = field(default_factory=list)
    organizer: str = ""
    status: str = "confirmed"  # confirmed | tentative | cancelled
    description: str = ""
    proposed_attendees: list[str] = field(default_factory=list)


@dataclass
class Draft:
    id: str
    thread_id: str
    to: list[str]
    subject: str
    body: str
    cc: list[str] = field(default_factory=list)


@dataclass
class ChatMessage:
    id: str
    channel: str
    user_email: str
    user_name: str
    text: str
    ts: datetime
    mentions: list[str] = field(default_factory=list)  # emails of mentioned users
    reply_count: int = 0
