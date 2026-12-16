"""Real connectors against stub API clients. No network calls are made."""

import base64
from datetime import datetime, timezone

import pytest

from exec_assistant_mcp.connectors.google import SCOPES, GmailConnector, GoogleCalendarConnector, parse_gmail_message
from exec_assistant_mcp.connectors.slack import SLACK_SCOPES, SlackConnector
from exec_assistant_mcp.connectors.tokens import FileTokenStore, TokenStoreError
from exec_assistant_mcp.models import Event


class Call:
    def __init__(self, result, log, name, kwargs):
        self.result, self.log, self.name, self.kwargs = result, log, name, kwargs

    def execute(self):
        self.log.append((self.name, self.kwargs))
        return self.result


class Stub:
    """Records chained Google API calls like service.users().drafts().create(...)."""

    def __init__(self, responses, log=None, path=""):
        self.responses, self.log, self.path = responses, log if log is not None else [], path

    def __getattr__(self, name):
        path = f"{self.path}.{name}" if self.path else name

        def method(*args, **kwargs):
            if path in self.responses:
                result = self.responses[path]
                return Call(result(kwargs) if callable(result) else result, self.log, path, kwargs)
            if path.endswith("list_next"):
                return None
            return Stub(self.responses, self.log, path)

        return method


def gmail_msg(mid, sender="Maria Gomez <maria@acmefreight.test>", body="Can you confirm?", labels=("UNREAD",)):
    data = base64.urlsafe_b64encode(body.encode()).decode()
    return {
        "id": mid, "threadId": "th1", "labelIds": list(labels),
        "payload": {"mimeType": "multipart/alternative", "headers": [
            {"name": "From", "value": sender}, {"name": "To", "value": "Dana <dana@northwind.test>"},
            {"name": "Subject", "value": "Shipments"}, {"name": "Date", "value": "Tue, 15 Dec 2026 16:40:00 -0500"},
            {"name": "Message-ID", "value": "<abc@acme>"},
        ], "parts": [{"mimeType": "text/plain", "body": {"data": data}}]},
    }


def test_scopes_are_least_privilege():
    assert not any(s.endswith(("/gmail.modify", "/gmail.send", "mail.google.com/", "/calendar")) for s in SCOPES)
    assert not any(s.endswith(":write") for s in SLACK_SCOPES)


def test_parse_gmail_message():
    e = parse_gmail_message(gmail_msg("m1"))
    assert e.sender == "maria@acmefreight.test" and e.sender_name == "Maria Gomez"
    assert e.to == ["dana@northwind.test"] and e.unread and e.body == "Can you confirm?"


def test_gmail_create_draft_does_not_send():
    log = []
    stub = Stub({
        "users.threads.get": {"messages": [gmail_msg("m1")]},
        "users.messages.get": gmail_msg("m1"),
        "users.drafts.create": {"id": "d1"},
    }, log)
    draft = GmailConnector(stub, "dana@northwind.test").create_draft("th1", ["maria@acmefreight.test"], "Re: Shipments", "Hi")
    assert draft.id == "d1"
    names = [n for n, _ in log]
    assert "users.drafts.create" in names and "users.drafts.send" not in names
    create = dict(log)["users.drafts.create"]
    assert create["body"]["message"]["threadId"] == "th1"
    raw = base64.urlsafe_b64decode(create["body"]["message"]["raw"]).decode()
    assert "In-Reply-To: <abc@acme>" in raw and "To: maria@acmefreight.test" in raw


def test_calendar_hold_sends_no_updates_and_invites_do():
    log = []
    item = {"id": "ev1", "summary": "Hold", "status": "tentative",
            "start": {"dateTime": "2026-12-18T16:00:00-05:00"}, "end": {"dateTime": "2026-12-18T16:30:00-05:00"}}
    stub = Stub({"events.insert": item, "events.patch": {**item, "status": "confirmed"}}, log)
    cal = GoogleCalendarConnector(stub, "dana@northwind.test")
    start = datetime(2026, 12, 18, 21, tzinfo=timezone.utc)
    cal.create_hold(Event(id="", title="Hold", start=start, end=start, proposed_attendees=["m@a.test"]))
    insert = dict(log)["events.insert"]
    assert insert["sendUpdates"] == "none" and "attendees" not in insert["body"]
    assert insert["body"]["status"] == "tentative"
    cal.send_invites("ev1", ["m@a.test"])
    assert dict(log)["events.patch"]["sendUpdates"] == "all"


def test_calendar_free_busy_unknown_is_none():
    stub = Stub({"freebusy.query": {"calendars": {
        "a@x.test": {"busy": [{"start": "2026-12-17T14:00:00Z", "end": "2026-12-17T15:00:00Z"}]},
        "b@y.test": {"errors": [{"reason": "notFound"}]},
    }}})
    out = GoogleCalendarConnector(stub, "d@x.test").free_busy(["a@x.test", "b@y.test"], datetime.now(timezone.utc), datetime.now(timezone.utc))
    assert len(out["a@x.test"]) == 1 and out["b@y.test"] is None


class FakeSlackClient:
    def __init__(self):
        self.calls = []

    def conversations_list(self, **kw):
        return {"channels": [{"name": "exec-team", "id": "C1", "is_member": True}, {"name": "random", "id": "C2", "is_member": False}]}

    def conversations_history(self, **kw):
        self.calls.append(kw)
        return {"messages": [
            {"ts": "1765900000.000100", "user": "U2", "text": "<@U1> can you approve?"},
            {"ts": "1765900001.000100", "subtype": "channel_join", "user": "U3"},
        ]}

    def users_info(self, user):
        return {"user": {"real_name": {"U1": "Dana Okafor", "U2": "Sam Reyes"}[user],
                         "profile": {"email": {"U1": "dana@northwind.test", "U2": "sam@northwind.test"}[user]}}}


def test_slack_history_maps_users_and_mentions():
    client = FakeSlackClient()
    slack = SlackConnector(client, channels=["exec-team"])
    assert slack.list_channels() == ["exec-team"]
    msgs = slack.history("#exec-team", datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert len(msgs) == 1
    assert msgs[0].user_email == "sam@northwind.test" and msgs[0].mentions == ["dana@northwind.test"]
    with pytest.raises(KeyError):
        slack.history("random", datetime(2026, 12, 1, tzinfo=timezone.utc))


def test_token_store_refuses_paths_inside_project(tmp_path):
    with pytest.raises(TokenStoreError):
        FileTokenStore(tmp_path / "tokens", project_root=tmp_path)
    store = FileTokenStore(tmp_path / "outside", project_root=tmp_path / "project")
    store.save("google", "{}")
    assert store.load("google") == "{}"
    assert oct((tmp_path / "outside" / "google").stat().st_mode)[-3:] == "600"
