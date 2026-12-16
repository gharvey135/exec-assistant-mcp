"""Slack connector (slack_sdk WebClient). Read-only: it has no method that posts."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any

from ..models import ChatMessage

MENTION = re.compile(r"<@([A-Z0-9]+)>")

# Bot token scopes this connector needs. Nothing with :write.
SLACK_SCOPES = ["channels:read", "channels:history", "groups:read", "groups:history", "users:read", "users:read.email"]


class SlackConnector:
    def __init__(self, client: Any, channels: list[str] | None = None) -> None:
        self.client = client
        self.allowed = [c.lstrip("#") for c in channels or []]
        self._channel_ids: dict[str, str] | None = None
        self._users: dict[str, tuple[str, str]] = {}

    @classmethod
    def from_env(cls, channels: list[str] | None = None) -> SlackConnector:  # pragma: no cover - needs a token
        from slack_sdk import WebClient

        return cls(WebClient(token=os.environ["SLACK_BOT_TOKEN"]), channels)

    def _channels(self) -> dict[str, str]:
        if self._channel_ids is None:
            ids: dict[str, str] = {}
            cursor = None
            while True:
                resp = self.client.conversations_list(types="public_channel,private_channel", limit=200, cursor=cursor,
                                                      exclude_archived=True)
                for ch in resp["channels"]:
                    if ch.get("is_member"):
                        ids[ch["name"]] = ch["id"]
                cursor = resp.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break
            self._channel_ids = ids
        if self.allowed:
            return {k: v for k, v in self._channel_ids.items() if k in self.allowed}
        return self._channel_ids

    def _user(self, user_id: str) -> tuple[str, str]:
        if user_id not in self._users:
            profile = self.client.users_info(user=user_id)["user"]
            email = profile.get("profile", {}).get("email", f"{user_id}@slack.invalid").lower()
            self._users[user_id] = (email, profile.get("real_name") or profile.get("name", user_id))
        return self._users[user_id]

    def list_channels(self) -> list[str]:
        return sorted(self._channels())

    def history(self, channel: str, since: datetime) -> list[ChatMessage]:
        name = channel.lstrip("#")
        channel_id = self._channels().get(name)
        if channel_id is None:
            raise KeyError(f"Bot is not a member of #{name} or it is not in SLACK_CHANNELS")
        resp = self.client.conversations_history(channel=channel_id, oldest=str(since.timestamp()), limit=200)
        out = []
        for m in resp["messages"]:
            if m.get("subtype") in {"channel_join", "channel_leave", "bot_message"} or "user" not in m:
                continue
            email, real_name = self._user(m["user"])
            out.append(ChatMessage(
                id=m["ts"],
                channel=name,
                user_email=email,
                user_name=real_name,
                text=m.get("text", ""),
                ts=datetime.fromtimestamp(float(m["ts"]), tz=timezone.utc),
                mentions=[self._user(uid)[0] for uid in MENTION.findall(m.get("text", ""))],
                reply_count=m.get("reply_count", 0),
            ))
        return sorted(out, key=lambda x: x.ts)
