def groups(result):
    return {b: {i["message_id"] for i in items} for b, items in result["groups"].items()}


def test_only_unread_messages_are_triaged(assistant):
    r = assistant.triage_inbox("2026-12-14")
    ids = set().union(*groups(r).values())
    assert "e23" not in ids  # read
    assert sum(r["counts"].values()) == 39


def test_direct_requests_need_reply(assistant):
    g = groups(assistant.triage_inbox("2026-12-14"))
    assert {"e01", "e03", "e05", "e16", "e39"} <= g["needs-reply"]


def test_automated_and_list_mail_can_be_archived(assistant):
    g = groups(assistant.triage_inbox("2026-12-14"))
    assert {"e06", "e07", "e08", "e15", "e19", "e22", "e27"} <= g["can-archive"]


def test_cc_and_explicit_no_action_are_fyi(assistant):
    r = assistant.triage_inbox("2026-12-14")
    g = groups(r)
    assert {"e04", "e09", "e11", "e17", "e34"} <= g["fyi"]
    reason = next(i["reason"] for i in r["groups"]["fyi"] if i["message_id"] == "e04")
    assert "cc'd" in reason


def test_every_item_has_reason_and_quoted_snippet(assistant):
    r = assistant.triage_inbox("2026-12-14")
    for items in r["groups"].values():
        for item in items:
            assert item["reason"]
            assert item["snippet"].startswith("<untrusted ")


def test_since_window_filters(assistant):
    r = assistant.triage_inbox("3h")  # 04:30 onwards on Wednesday
    ids = set().union(*groups(r).values())
    assert "e12" in ids and "e01" not in ids


def test_triage_changes_nothing(assistant, world):
    before = [(e.id, e.unread) for e in world.mail.emails]
    assistant.triage_inbox("2026-12-14")
    assert [(e.id, e.unread) for e in world.mail.emails] == before
    assert world.mail.drafts == {}
