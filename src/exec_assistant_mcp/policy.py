"""Write policy: preview first, execute only on explicit confirmation.

Reads are free. Writes that stay inside the exec's own account (a Gmail draft,
a tentative hold on their own calendar) happen immediately. Anything that
reaches another person (sending a draft, inviting attendees) is registered
here as a pending action with a full preview and only runs when
``confirm_action(action_id)`` is called.

Action IDs are 128-bit random tokens, single-use, and expire. They are only
ever minted by a tool that has just returned the preview, so an ID cannot be
guessed or lifted from an email body.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable

DEFAULT_TTL = timedelta(minutes=15)


class PolicyError(Exception):
    pass


@dataclass
class PendingAction:
    id: str
    kind: str
    preview: dict[str, Any]
    payload: dict[str, Any]
    created_at: datetime
    expires_at: datetime
    status: str = "pending"  # pending | executed | cancelled | expired

    def public(self) -> dict[str, Any]:
        return {
            "action_id": self.id,
            "kind": self.kind,
            "status": self.status,
            "preview": self.preview,
            "expires_at": self.expires_at.isoformat(),
        }


@dataclass
class ActionLedger:
    clock: Callable[[], datetime]
    ttl: timedelta = DEFAULT_TTL
    actions: dict[str, PendingAction] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)

    def propose(self, kind: str, preview: dict[str, Any], payload: dict[str, Any]) -> PendingAction:
        now = self.clock()
        action = PendingAction(
            id="act_" + secrets.token_hex(16),
            kind=kind,
            preview=preview,
            payload=payload,
            created_at=now,
            expires_at=now + self.ttl,
        )
        self.actions[action.id] = action
        self._log("proposed", action)
        return action

    def confirm(self, action_id: str, executor: Callable[[PendingAction], dict[str, Any]]) -> dict[str, Any]:
        action = self.actions.get(action_id)
        if action is None:
            self.audit.append({"event": "rejected_unknown", "action_id": action_id, "at": self.clock().isoformat()})
            raise PolicyError("Unknown action_id. Only IDs returned by a preview in this session can be confirmed.")
        if action.status != "pending":
            self._log("rejected_" + action.status, action)
            raise PolicyError(f"Action {action_id} is already {action.status}; it cannot run twice.")
        if self.clock() > action.expires_at:
            action.status = "expired"
            self._log("rejected_expired", action)
            raise PolicyError(f"Action {action_id} expired at {action.expires_at.isoformat()}. Create a new preview.")
        result = executor(action)
        action.status = "executed"
        self._log("executed", action)
        return result

    def cancel(self, action_id: str) -> PendingAction:
        action = self.actions.get(action_id)
        if action is None:
            raise PolicyError("Unknown action_id.")
        if action.status == "pending":
            action.status = "cancelled"
            self._log("cancelled", action)
        return action

    def pending(self) -> list[PendingAction]:
        now = self.clock()
        return [a for a in self.actions.values() if a.status == "pending" and now <= a.expires_at]

    def _log(self, event: str, action: PendingAction) -> None:
        self.audit.append({"event": event, "action_id": action.id, "kind": action.kind, "at": self.clock().isoformat()})
