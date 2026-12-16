"""Builds an ExecAssistant for demo mode or for the real connectors."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta

from .assistant import ExecAssistant
from .connectors.fake import FakeWorld, fake_world
from .directory import Directory


@dataclass
class FrozenClock:
    """A settable clock so the demo and tests are deterministic."""

    current: datetime

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)


def build_demo() -> tuple[ExecAssistant, FakeWorld, FrozenClock]:
    world = fake_world()
    clock = FrozenClock(world.week.now)
    assistant = ExecAssistant(
        mail=world.mail,
        calendar=world.calendar,
        chat=world.chat,
        directory=Directory(world.week.people),
        exec_email=world.week.exec_email,
        clock=clock,
    )
    return assistant, world, clock


def build_real() -> ExecAssistant:
    """Wire the real connectors from environment variables (see .env.example)."""
    from zoneinfo import ZoneInfo

    from .connectors.google import GmailConnector, GoogleCalendarConnector, build_services
    from .connectors.slack import SlackConnector

    exec_email = os.environ["EXEC_ASSISTANT_EXEC_EMAIL"]
    tz = os.environ.get("EXEC_ASSISTANT_TIMEZONE", "America/New_York")
    directory_path = os.environ.get("EXEC_ASSISTANT_DIRECTORY")
    directory = Directory.from_json(directory_path, default_tz=tz) if directory_path else Directory([], default_tz=tz)

    gmail_service, calendar_service = build_services()
    channels = [c.strip() for c in os.environ.get("SLACK_CHANNELS", "").split(",") if c.strip()]
    chat = SlackConnector.from_env(channels=channels)
    return ExecAssistant(
        mail=GmailConnector(gmail_service, exec_email),
        calendar=GoogleCalendarConnector(calendar_service, exec_email),
        chat=chat,
        directory=directory,
        exec_email=exec_email,
        clock=lambda: datetime.now(ZoneInfo(tz)),
    )
