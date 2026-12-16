"""Connector interfaces.

Every tool talks to these protocols, never to a provider SDK. There are three
families of implementation:

* ``fake``   - in-memory fixtures (tests, eval, ``--demo``)
* ``google`` - Gmail and Google Calendar via google-api-python-client
* ``slack``  - Slack Web API via slack_sdk

Write methods are deliberately narrow: create a draft, send a draft that
already exists, create an event, add attendees to an event. There is no
"send arbitrary email" or "forward" method anywhere in the interface, so no
tool can be talked into one.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ..models import ChatMessage, Draft, Email, Event


class MailConnector(Protocol):
    def list_messages(self, since: datetime, unread_only: bool = False) -> list[Email]: ...

    def get_thread(self, thread_id: str) -> list[Email]: ...

    def create_draft(self, thread_id: str, to: list[str], subject: str, body: str) -> Draft: ...

    def send_draft(self, draft_id: str) -> str: ...


class CalendarConnector(Protocol):
    def list_events(self, start: datetime, end: datetime) -> list[Event]: ...

    def free_busy(
        self, emails: list[str], start: datetime, end: datetime
    ) -> dict[str, list[tuple[datetime, datetime]] | None]:
        """Busy intervals per email. ``None`` means availability is unknown."""
        ...

    def create_hold(self, event: Event) -> Event:
        """Create a tentative event on the exec's calendar with no invitations."""
        ...

    def send_invites(self, event_id: str, attendees: list[str]) -> Event:
        """Add attendees to an existing event and notify them."""
        ...


class ChatConnector(Protocol):
    def list_channels(self) -> list[str]: ...

    def history(self, channel: str, since: datetime) -> list[ChatMessage]: ...
