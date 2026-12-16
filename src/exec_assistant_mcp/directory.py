"""People directory: names, time zones and working hours.

Calendar APIs expose busy blocks for other people but not their working hours
or time zone, so we keep a small directory. In real mode it is loaded from a
JSON file (``EXEC_ASSISTANT_DIRECTORY``); unknown people get the exec's time
zone with 09:00-17:00 and are marked ``assumed`` so the caller can say so.
"""

from __future__ import annotations

import json
from datetime import time
from pathlib import Path

from .models import Person


def _parse_time(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


class Directory:
    def __init__(self, people: list[Person], default_tz: str = "America/New_York") -> None:
        self._people = {p.email.lower(): p for p in people}
        self.default_tz = default_tz

    def get(self, email: str) -> Person:
        email = email.strip().lower()
        if email in self._people:
            return self._people[email]
        return Person(email=email, name=email.split("@")[0], tz=self.default_tz, assumed=True)

    def known(self, email: str) -> bool:
        return email.strip().lower() in self._people

    def name(self, email: str) -> str:
        return self.get(email).name

    @classmethod
    def from_json(cls, path: str | Path, default_tz: str = "America/New_York") -> Directory:
        raw = json.loads(Path(path).read_text())
        people = [
            Person(
                email=item["email"],
                name=item.get("name", item["email"]),
                tz=item.get("tz", default_tz),
                work_start=_parse_time(item.get("work_start", "09:00")),
                work_end=_parse_time(item.get("work_end", "17:00")),
            )
            for item in raw["people"]
        ]
        return cls(people, default_tz=raw.get("default_tz", default_tz))
